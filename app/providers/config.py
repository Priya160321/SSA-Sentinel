"""
Provider-specific configuration (spec section 70). Space-Track needs
username/password; N2YO needs an API key; CelesTrak needs neither. These
are separate classes rather than one generic "credentials" blob, because
treating them identically is exactly the kind of weak assumption spec
section 4 asks us to fix.
"""
from __future__ import annotations

from dataclasses import dataclass
from app.core.settings import get_settings


@dataclass
class CelesTrakConfig:
    base_url: str = "https://celestrak.org/NORAD/elements/gp.php"

    def is_configured(self) -> bool:
        return True  # no credentials required


@dataclass
class SpaceTrackConfig:
    username: str = ""
    password: str = ""
    base_url: str = "https://www.space-track.org"

    @classmethod
    def from_env(cls) -> "SpaceTrackConfig":
        settings = get_settings()
        return cls(
            username=settings.spacetrack_username,
            password=settings.spacetrack_password.get_secret_value(),
        )

    def is_configured(self) -> bool:
        return bool(self.username and self.password)


@dataclass
class N2YOConfig:
    api_key: str = ""
    base_url: str = "https://api.n2yo.com/rest/v1/satellite"

    @classmethod
    def from_env(cls) -> "N2YOConfig":
        return cls(api_key=get_settings().n2yo_api_key.get_secret_value())

    def is_configured(self) -> bool:
        return bool(self.api_key)
