from typing import ClassVar

from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    App-wide settings read from environment variables.

    Attributes:
        recent_upload_days (int): Highlight channels with uploads younger than this number of days (default: 3).
        refresh_interval_minutes (int): How often to refresh the list of available videos, in minutes (default: 60).
    """

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        # Reject inputs that require implicit type coercion
        strict=True,
        # Prevent settings from being mutated after construction
        frozen=True,
        # Disallow arbitrary non-Pydantic types
        arbitrary_types_allowed=False,
        # Treat empty environment variables as missing
        env_ignore_empty=True,
        # `extra="forbid"` and `validate_default=True` are already enabled by default
    )

    recent_upload_days: PositiveInt = 3
    refresh_interval_minutes: PositiveInt = 60


settings = Settings()
