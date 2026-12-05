"""
CelesTrak provider. CelesTrak's GP (General Perturbations) endpoint
returns TLE text for a given CATNR (catalog number) with no
authentication. One request per satellite is used for clarity and to
keep rate-limit behavior simple and conservative (spec section 72); a
production system with many tracked satellites would batch this via
CelesTrak's group endpoints instead.
"""
from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.providers.base import TLEProvider, ProviderFetchResult, RawTLERecord, RawOrbitalRecord
from app.providers.config import CelesTrakConfig


class CelesTrakProvider(TLEProvider):
    name = "CelesTrak"

    def __init__(self, config: CelesTrakConfig | None = None, timeout_seconds: float = 10.0):
        self.config = config or CelesTrakConfig()
        self.timeout_seconds = timeout_seconds

    def is_configured(self) -> bool:
        return self.config.is_configured()

    async def fetch_omm(self, object_ids: list[str]) -> list[RawOrbitalRecord]:
        """Fetch bounded OMM-field JSON requests; caller enforces persistent rate limits."""
        records = []
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            for object_id in object_ids:
                response = await client.get(self.config.base_url, params={"CATNR": object_id, "FORMAT": "json"})
                response.raise_for_status()
                records.append(RawOrbitalRecord(object_id=object_id, payload=response.content,
                    source=self.name, retrieved_at=datetime.now(timezone.utc)))
        return records

    async def fetch_tles(self, norad_ids: list[int]) -> ProviderFetchResult:
        records: list[RawTLERecord] = []
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                for norad_id in norad_ids:
                    try:
                        resp = await client.get(
                            self.config.base_url,
                            params={"CATNR": norad_id, "FORMAT": "tle"},
                        )
                        resp.raise_for_status()
                        lines = [l for l in resp.text.strip().splitlines() if l.strip()]
                        if len(lines) < 3:
                            # CelesTrak returns "No GP data found" (or similar)
                            # for an unknown/decayed object -- this is a
                            # per-satellite miss, not a provider-wide failure.
                            continue
                        name, line1, line2 = lines[0].strip(), lines[1], lines[2]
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
                        # A single satellite request returned an HTTP error
                        # status (e.g. 404) -- a per-satellite miss, not a
                        # reason to abandon the rest of the batch.
                        continue
                    # Note: httpx.TransportError (connection refused, DNS
                    # failure, timeout) is deliberately NOT caught here --
                    # those are provider-wide outages and must propagate to
                    # the outer handler so the whole provider is correctly
                    # reported as unavailable (spec section 71), not
                    # mistaken for a per-satellite miss.
            return ProviderFetchResult(provider=self.name, success=True, records=records)
        except Exception as exc:
            # Provider-wide failure (e.g. DNS/connection failure) -- reported,
            # never raised, so the pipeline continues with other providers
            # (spec section 8/9's "provider failure must not break the system").
            return ProviderFetchResult(provider=self.name, success=False, records=[], error=str(exc))
