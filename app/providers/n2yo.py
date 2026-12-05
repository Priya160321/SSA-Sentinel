"""
N2YO provider. N2YO's /tle/{id} endpoint returns JSON with a single "tle"
string field containing line1 and line2 separated by \\r\\n. Requires an
API key passed as a query parameter.
"""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.providers.base import TLEProvider, ProviderFetchResult, RawTLERecord
from app.providers.config import N2YOConfig


class N2YOProvider(TLEProvider):
    name = "N2YO"

    def __init__(self, config: N2YOConfig | None = None, timeout_seconds: float = 10.0):
        self.config = config or N2YOConfig.from_env()
        self.timeout_seconds = timeout_seconds

    def is_configured(self) -> bool:
        return self.config.is_configured()

    async def fetch_tles(self, norad_ids: list[int]) -> ProviderFetchResult:
        if not self.is_configured():
            return ProviderFetchResult(
                provider=self.name, success=False, records=[],
                error="N2YO API key not configured",
            )

        records: list[RawTLERecord] = []
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                for norad_id in norad_ids:
                    try:
                        resp = await client.get(
                            f"{self.config.base_url}/tle/{norad_id}",
                            params={"apiKey": self.config.api_key},
                        )
                        resp.raise_for_status()
                        payload = resp.json()
                        tle_text = payload.get("tle", "")
                        if not tle_text:
                            continue
                        parts = [p for p in tle_text.replace("\r", "").split("\n") if p.strip()]
                        if len(parts) < 2:
                            continue
                        line1, line2 = parts[0], parts[1]
                        info = payload.get("info", {})
                        name = info.get("satname", f"NORAD {norad_id}")
                        records.append(RawTLERecord(
                            satellite_name=name,
                            norad_id=norad_id,
                            line1=line1,
                            line2=line2,
                            source=self.name,
                            source_record_id=str(norad_id),
                            retrieved_at=datetime.now(timezone.utc),
                        ))
                    except httpx.HTTPStatusError:
                        # Per-satellite HTTP error status -- not a provider-
                        # wide outage. See celestrak.py for the same
                        # distinction and why TransportError must propagate.
                        continue
            return ProviderFetchResult(provider=self.name, success=True, records=records)
        except Exception as exc:
            return ProviderFetchResult(provider=self.name, success=False, records=[], error=str(exc))
