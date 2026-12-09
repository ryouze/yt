# yt

[![CI: Run automated tests](https://github.com/ryouze/yt/actions/workflows/ci-tests.yml/badge.svg)](https://github.com/ryouze/yt/actions/workflows/ci-tests.yml)

A YouTube subscription manager with AI-based video summarization.

This is part of my [home server stack](https://github.com/ryouze/home-server).

![Homepage](screenshots/homepage.jpeg)

## Features

- Add YouTube channels to a `SQLite` database
- Fetch 5 latest videos for each YouTube channel using `yt-dlp`
- Generate a short summary of a video using `Ollama` by using YouTube's subtitles

TODO: Generate a summary for all videos in the background

## Motivation

I try to avoid Google services, but I still watch YouTube occasionally.

To manage my "subscriptions", I originally wrote [`yt-table`](https://github.com/ryouze/yt-table) in C++. It provides a small CLI and generates a plain HTML table. It works well on a single machine, but accessing the same list from a phone, tablet, or another computer is inconvenient.

Since I already run a Docker-based home server, I built this simple self-hosted CRUD application with Streamlit so that I can manage and access my YouTube subscriptions from any device.

## Installation

### Docker (end users)

> [!NOTE]
> I plan to add GHCR (GitHub Container Registry) support via CI/CD later.

1. Create a directory to store the SQLite database:
   ```sh
   mkdir -p /srv/yt/data
   ```
2. Make sure you have an [Ollama](https://ollama.com) instance up-and-running, possibly inside Docker.
3. Add this service to your Docker stack, ensuring that all `OLLAMA_*` variables are correct:
   ```yaml
   services:
     yt:
       build:
         context: "https://github.com/ryouze/yt.git"
       container_name: "yt"
       user: "1000:1000"
       # environment:
       #   # Defaults to `60` if missing
       #   REFRESH_INTERVAL_MINUTES: "60"
       #   # Defaults to `3` if missing
       #   RECENT_UPLOAD_DAYS: "3"
       #   # Defaults to `false` if missing; set to `true` to use the OS certificate store for Ollama HTTPS
       #   OLLAMA_USE_SYSTEM_CERTS: "false"
       #   # Defaults to `http://ollama:11434` if missing, which is Ollama's default port in Docker
       #   OLLAMA_HOST: "http://ollama:11434"
       #   # Defaults to `LiquidAI/lfm2.5-350m:q4_k_m` if missing, which is a small edge model
       #   OLLAMA_MODEL: "LiquidAI/lfm2.5-350m:q4_k_m"
       #   # An optional subpath for reverse proxies
       #   # STREAMLIT_SERVER_BASE_URL_PATH: /yt
       ports:
         - "8501:8501"
       volumes:
         - "/srv/yt/data:/app/data"
       restart: "unless-stopped"
   ```
4. Build and start the container:
   ```sh
   docker compose up -d --build
   ```
5. Open the application in your browser at `http://YOUR_SERVER_IP:8501`.

### Local (developers)

1. Install the project (this includes the `test` and `dev` dependencies):
   ```sh
   uv sync
   ```
2. Start the application (use an external Ollama instance):
   ```sh
   OLLAMA_USE_SYSTEM_CERTS=true OLLAMA_HOST=https://debian.local/ollama streamlit run src/yt/streamlit_app.py
   ```
