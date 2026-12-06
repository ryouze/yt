import json
from datetime import UTC, date, datetime

from loguru import logger
from pydantic import HttpUrl
from yt_dlp import YoutubeDL

from yt.structures import Subscription, SubscriptionStatus, Video


def fetch_subscription_status(subscription: Subscription) -> SubscriptionStatus:
    """Retrieve the YouTube subscription status from the internet: current channel name and the latest N videos."""
    # We need to retrieve more content than necessary because YouTube also returns live streams, shorts, etc.
    requested_video_amount: int = 5
    requested_total_amount: int = 15

    logger.info("Fetching subscription status for {}", subscription.channel_url)

    yt_dlp_options: dict[str, object] = {
        # Hide routine progress messages while keeping warnings and errors visible
        "quiet": True,
        # Process playlist entries as yt-dlp receives them instead of parsing the entire playlist first
        "lazy_playlist": True,
        # Do not open every individual video page when the channel tab already provides the metadata we need
        "extract_flat": "in_playlist",
        # Inspect only the first N entries from the channel's Videos tab
        "playlist_items": f"1:{requested_total_amount}",
        # Enable approximate upload timestamps from YouTube channel listings
        "extractor_args": {"youtubetab": {"approximate_date": ["true"]}},
    }

    with YoutubeDL(yt_dlp_options) as youtube_dl:  # pyright: ignore[reportArgumentType]
        channel_data = youtube_dl.extract_info(
            download=False,
            url=str(subscription.channel_videos_url),
        )

    # yt-dlp can return `None` if an extractor returns no result despite its return type annotation
    if channel_data is None:  # pyright: ignore[reportUnnecessaryComparison]
        msg: str = f"yt-dlp returned no data for {subscription.channel_url}"
        raise RuntimeError(msg)

    # We do not store the channel name inside the SQLite database because it can change, and keeping it up to date
    # sounds like a good example of over-engineering
    channel_name: str | None = channel_data.get("channel")

    if not channel_name:
        msg: str = f"yt-dlp returned no channel name for {subscription.channel_url}"
        raise RuntimeError(msg)

    # We will compare each video against the current's date
    current_date: date = datetime.now(UTC).date()

    videos: list[Video] = []

    for entry in channel_data.get("entries", []):
        if entry is None:
            logger.debug("Skipping empty yt-dlp entry for {}", subscription.channel_url)
            continue

        video_id: str | None = entry.get("id")
        video_url: str | None = entry.get("url")
        title: str | None = entry.get("title")

        if video_id is None or video_url is None or title is None:
            logger.debug("Skipping incomplete yt-dlp entry for {}", subscription.channel_url)
            continue

        # Reject YouTube Shorts if yt-dlp identifies an entry as one
        if "/shorts/" in video_url:
            logger.debug("Skipping YouTube Short {} for {}", video_url, subscription.channel_url)
            continue

        # Reject current, upcoming, and archived live streams
        live_status: str | None = entry.get("live_status")

        if live_status not in (None, "not_live"):
            logger.debug("Skipping {} video {} for {}", live_status, video_url, subscription.channel_url)
            continue

        # Reject members-only videos
        availability: str | None = entry.get("availability")

        if availability == "subscriber_only":
            logger.debug("Skipping members-only video {} for {}", video_url, subscription.channel_url)
            continue

        # Calculate upload age in UTC calendar days, using the Unix epoch when the timestamp is unavailable
        timestamp: int | float = entry.get("timestamp") or 0
        upload_date: date = datetime.fromtimestamp(timestamp, tz=UTC).date()
        upload_age_days: int = (current_date - upload_date).days

        videos.append(
            Video(
                video_title=title,
                video_url=HttpUrl(video_url),
                upload_age_days=upload_age_days,
                # Use YouTube's fixed small 16:9 thumbnail
                thumbnail_url=HttpUrl(f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"),
            ),
        )

        if len(videos) >= requested_video_amount:
            break

    logger.info(
        "Fetched subscription status for {}: {} with {} videos",
        subscription.channel_url,
        channel_name,
        len(videos),
    )

    return SubscriptionStatus(
        videos=videos,
        name=channel_name,
    )


def fetch_video_transcript(video: Video) -> str | None:
    """Retrieve the YouTube video transcription from the internet."""
    logger.info("Fetching video transcript for {}", video.video_url)

    yt_dlp_options: dict[str, object] = {
        # Hide routine progress messages while keeping warnings and errors visible
        "quiet": True,
        # Process only the video when its URL also contains a playlist reference
        "noplaylist": True,
        # Allow selection of uploader-provided captions without writing files when `download=False`
        "writesubtitles": True,
        # Also allow automatically generated captions, including their English translations
        "writeautomaticsub": True,
        # Prefer `en-orig`, then `en`, then other English codes matched by the `en-.*` regular expression
        "subtitleslangs": ["en-orig", "en", "en-.*"],
        # Select JSON captions so we can extract text fragments separately from their timestamps
        "subtitlesformat": "json3",
        # Continue when playable video or audio formats are unavailable because we only need captions
        "ignore_no_formats_error": True,
        "extractor_args": {
            "youtube": {
                # Explicitly accept the default clients to suppress the missing JavaScript runtime warning:
                # > WARNING: [youtube] No supported JavaScript runtime could be found. Only deno is enabled by default;
                # > to use another runtime add  --js-runtimes RUNTIME[:PATH]  to your command/config.
                # > YouTube extraction without a JS runtime has been deprecated, and some formats may be missing.
                # > See  https://github.com/yt-dlp/yt-dlp/wiki/EJS  for details on installing one
                "player_client": ["default"],
            },
        },
    }

    with YoutubeDL(yt_dlp_options) as youtube_dl:  # pyright: ignore[reportArgumentType]
        video_data = youtube_dl.extract_info(
            download=False,
            url=str(video.video_url),
        )

        # yt-dlp can return `None` if an extractor returns no result despite its return type annotation
        if video_data is None:  # pyright: ignore[reportUnnecessaryComparison]
            msg: str = f"yt-dlp returned no data for {video.video_url}"
            raise RuntimeError(msg)

        # Reject playlist results because this function expects a single video
        if "entries" in video_data:
            msg: str = f"Expected a single YouTube video for {video.video_url}"
            raise ValueError(msg)

        requested_subtitles: dict[str, dict[str, str]] = video_data.get("requested_subtitles") or {}
        caption_url: str | None = None

        for language, caption in requested_subtitles.items():
            # yt-dlp can fall back to another format when JSON captions are unavailable
            if caption.get("ext") != "json3":
                continue

            # Stop at the first selected JSON track that has a download URL
            caption_url = caption.get("url")
            if caption_url:
                logger.debug("Selected {} captions for {}", language, video.video_url)
                break

        if not caption_url:
            logger.warning("No English JSON captions available for {}", video.video_url)
            return None

        # Download the selected caption file as bytes through yt-dlp's HTTP client
        # TODO(ryouze): Should we use `requests` here?
        with youtube_dl.urlopen(caption_url) as response:
            caption_bytes: bytes = response.read()

        # Parse the downloaded JSON into Python dictionaries and lists
        caption_data: dict[str, object] = json.loads(caption_bytes)

    # YouTube stores captions as events containing smaller text fragments
    caption_events = caption_data.get("events", [])
    transcript_parts: list[str] = []

    for event in caption_events:
        # Events without text, such as timing or formatting events, produce an empty fragment list
        caption_segments = event.get("segs", [])
        caption_fragments: list[str] = []

        for segment in caption_segments:
            # Read the text from each fragment without its timing information
            segment_text: str = segment.get("utf8", "")
            caption_fragments.append(segment_text)

        # Fragments can split a word, so join them without inserting spaces
        caption_text: str = "".join(caption_fragments)
        transcript_parts.append(caption_text)

    # Insert spaces between separate caption events
    combined_transcript: str = " ".join(transcript_parts)

    # Split on whitespace to remove line breaks, tabs, and repeated spaces
    transcript_words: list[str] = combined_transcript.split()

    # Reassemble the transcript with exactly one space between words
    video_transcript: str = " ".join(transcript_words)

    logger.info("Fetched video transcript for {}: {} characters", video.video_url, len(video_transcript))

    # Return `None` if the captions contained no text after whitespace normalization
    return video_transcript or None
