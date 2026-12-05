from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.lab.profiles import derive_measurement


def run_software_synthetic(profile: dict, *, gate_ms: int) -> dict:
    gate_us = gate_ms * 1000
    samples = []
    started = datetime.now(timezone.utc)
    for point in profile["points"]:
        count = round(point["setpoint_hz"] * gate_us / 1_000_000)
        sample = {"seq": point["sequence"], "count": count, "gate_us": gate_us,
            "gate_start_us": int(point["offset_seconds"] * 1_000_000),
            "gate_end_us": int(point["offset_seconds"] * 1_000_000) + gate_us,
            "device_time_us": int(point["offset_seconds"] * 1_000_000) + gate_us,
            "host_arrival_at": (started + timedelta(seconds=point["offset_seconds"])).isoformat(),
            "raw_line": "software synthetic fixture", "flags": ["software_synthetic"],
            "expected_setpoint_hz": point["setpoint_hz"]}
        samples.append(derive_measurement(sample))
    return {"mode": "software_synthetic", "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(), "devices": {}, "commands": [],
        "raw_counts": samples, "raw_messages": [], "quality_flags": ["software_synthetic"],
        "gate_ms_requested": gate_ms}
