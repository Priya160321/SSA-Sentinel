from __future__ import annotations

import math
from datetime import datetime

SCENARIOS = {"baseline", "constant_offset", "curve_distortion"}


def build_profile(prediction, *, pass_index: int, lab_base_hz: float, dds_reference_hz: float,
                  scenario: str, offset_hz: float = 0, distortion_hz: float = 0) -> dict:
    if scenario not in SCENARIOS:
        raise ValueError("unsupported_profile_scenario")
    values = (lab_base_hz, dds_reference_hz, offset_hz, distortion_hz)
    if any(not math.isfinite(value) for value in values):
        raise ValueError("profile_values_must_be_finite")
    if lab_base_hz <= 0 or dds_reference_hz <= 0 or dds_reference_hz > 100_000_000:
        raise ValueError("invalid_lab_or_reference_frequency")
    if scenario == "constant_offset" and offset_hz == 0:
        raise ValueError("constant_offset_must_be_nonzero")
    if scenario == "curve_distortion" and distortion_hz == 0:
        raise ValueError("curve_distortion_must_be_nonzero")

    try:
        source_pass = prediction.results["passes"][pass_index]
        source_points = source_pass["samples"]
        nominal = float(prediction.inputs["nominal_downlink_hz"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError("prediction_pass_unavailable") from exc
    if len(source_points) < 2:
        raise ValueError("prediction_pass_requires_two_samples")
    rise = datetime.fromisoformat(source_pass["rise"])
    if (datetime.fromisoformat(source_pass["set"]) - rise).total_seconds() > 3600:
        # shortcut: one-hour profiles bound single-worker occupancy; raise after a scheduler supports longer runs.
        raise ValueError("profile_duration_exceeds_one_hour_worker_limit")
    if not math.isfinite(nominal) or nominal <= 0:
        raise ValueError("invalid_nominal_frequency")

    points = []
    previous = float("-inf")
    for index, source in enumerate(source_points):
        instant = datetime.fromisoformat(source["time"])
        offset_seconds = (instant - rise).total_seconds()
        doppler_hz = float(source["doppler_hz"])
        if not math.isfinite(offset_seconds) or offset_seconds <= previous or not math.isfinite(doppler_hz):
            raise ValueError("prediction_samples_not_finite_and_ordered")
        previous = offset_seconds
        injection_hz = 0.0
        if scenario == "constant_offset":
            injection_hz = offset_hz
        elif scenario == "curve_distortion":
            injection_hz = distortion_hz * (2 * index / (len(source_points) - 1) - 1)
        setpoint_hz = lab_base_hz + doppler_hz + injection_hz
        if not 0.1 <= setpoint_hz <= dds_reference_hz / 2:
            raise ValueError("profile_setpoint_outside_configured_dds_range")
        points.append({"sequence": index, "offset_seconds": offset_seconds,
            "predicted_satellite_hz": nominal + doppler_hz, "doppler_offset_hz": doppler_hz,
            "injected_offset_hz": injection_hz, "setpoint_hz": setpoint_hz,
            "expected_time": instant.isoformat()})
    return {"label": scenario, "scenario": scenario, "lab_base_hz": lab_base_hz,
        "settings": {"pass_index": pass_index, "nominal_downlink_hz": nominal,
            "dds_reference_hz": dds_reference_hz, "dds_max_hz": dds_reference_hz / 2,
            "offset_hz": offset_hz if scenario == "constant_offset" else 0,
            "distortion_hz": distortion_hz if scenario == "curve_distortion" else 0,
            "mapping": "lab_base_hz + (predicted_satellite_hz - nominal_downlink_hz) + injected_offset_hz"},
        "points": points}


def derive_measurement(sample: dict) -> dict:
    flags = list(sample.get("flags") or [])
    count = sample.get("count")
    gate_us = sample.get("gate_us")
    measured_hz = None
    if not isinstance(count, int) or count < 0:
        flags.append("invalid_raw_count")
    elif not isinstance(gate_us, int) or gate_us <= 0:
        flags.append("invalid_actual_gate_duration")
    else:
        measured_hz = count / (gate_us / 1_000_000)
    if sample.get("overflow"):
        flags.append("counter_overflow")
    if sample.get("reset"):
        flags.append("device_reset")
    if sample.get("discontinuity"):
        flags.append("timing_discontinuity")
    return {**sample, "measured_hz": measured_hz, "quality_flags": list(dict.fromkeys(flags))}
