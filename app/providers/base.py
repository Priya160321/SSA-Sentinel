"""
Provider abstraction (spec section 7). Every provider returns this common
internal model; the rest of the app never branches on which provider
supplied data. This is what lets one provider fail without affecting the
others (spec section 8).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class RawTLERecord:
    """Canonical internal representation (spec section 14)."""
    satellite_name: str
    norad_id: int
    line1: str
    line2: str
    source: str
    source_record_id: Optional[str]
    retrieved_at: datetime


@dataclass
class ProviderFetchResult:
    provider: str
    success: bool
    records: list[RawTLERecord]
    error: Optional[str] = None


@dataclass
class RawOrbitalRecord:
    object_id: str
    payload: bytes
    source: str
    retrieved_at: datetime


class TLEProvider(ABC):
    name: str = "unnamed"

    @abstractmethod
    async def fetch_tles(self, norad_ids: list[int]) -> ProviderFetchResult:
        """Fetch TLEs for the given NORAD IDs. Must never raise for
        ordinary failure modes (timeout, HTTP error, auth failure) --
        those are reported in ProviderFetchResult(success=False, error=...)
        so one provider's failure never breaks the pipeline (spec 8)."""
        raise NotImplementedError

    @abstractmethod
    def is_configured(self) -> bool:
        """Whether credentials/config needed by this provider are present."""
        raise NotImplementedError
