"""
Space-Track provider. Unlike CelesTrak, Space-Track requires a
session-cookie login (username/password POST to /ajaxauth/login) before
any data query. If credentials are absent, this provider reports itself
as unconfigured rather than attempting a doomed request.
"""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.providers.base import TLEProvider, ProviderFetchResult, RawTLERecord
from app.providers.config import SpaceTrackConfig


class SpaceTrackProvider(TLEProvider):
    name = "SpaceTrack"

    def __init__(self, config: SpaceTrackConfig | None = None, timeout_seconds: float = 15.0):
        self.config = config or SpaceTrackConfig.from_env()
        self.timeout_seconds = timeout_seconds

    def is_configured(self) -> bool:
        return self.config.is_configured()

    async def fetch_tles(self, norad_ids: list[int]) -> ProviderFetchResult:
        if not self.is_configured():
            return ProviderFetchResult(
                provider=self.name, success=False, records=[],
                error="Space-Track credentials not configured",
            )

        norad_csv = ",".join(str(n) for n in norad_ids)
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                login_resp = await client.post(
                    f"{self.config.base_url}/ajaxauth/login",
                    data={"identity": self.config.username, "password": self.config.password},
                )
                login_resp.raise_for_status()

                query_url = (
                    f"{self.config.base_url}/basicspacedata/query/class/gp/"
                    f"NORAD_CAT_ID/{norad_csv}/orderby/EPOCH desc/format/tle"
                )
                data_resp = await client.get(query_url)
                data_resp.raise_for_status()

            records: list[RawTLERecord] = []
            lines = [l for l in data_resp.text.strip().splitlines() if l.strip()]
            # Space-Track's raw TLE format endpoint returns line1/line2 pairs
            # without a name line; pair them up two at a time.
            for i in range(0, len(lines) - 1, 2):
                line1, line2 = lines[i], lines[i + 1]
                try:
                    norad_id = int(line1[2:7])
                except (ValueError, IndexError):
                    continue
                records.append(RawTLERecord(
                    satellite_name=f"NORAD {norad_id}",
                    norad_id=norad_id,
                    line1=line1,
                    line2=line2,
                    source=self.name,
                    source_record_id=str(norad_id),
                    retrieved_at=datetime.now(timezone.utc),
                ))
            return ProviderFetchResult(provider=self.name, success=True, records=records)
        except Exception as exc:
            return ProviderFetchResult(provider=self.name, success=False, records=[], error=str(exc))
