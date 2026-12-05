from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.lab.profiles import build_profile, derive_measurement
from app.lab.serial_runner import decode_line, run_hardware_profile
from app.lab.runner import run_software_synthetic


@pytest.fixture
def prediction():
    rise = datetime(2026, 12, 5, tzinfo=timezone.utc)
    samples = [
        {"time": rise.isoformat(), "doppler_hz": -120.0},
        {"time": (rise + timedelta(seconds=30)).isoformat(), "doppler_hz": 80.0},
    ]
    return SimpleNamespace(inputs={"nominal_downlink_hz": 145_800_000}, results={"passes": [{
        "rise": rise.isoformat(), "set": (rise + timedelta(seconds=60)).isoformat(), "samples": samples,
    }]})


def test_profile_preserves_signed_doppler_and_maps_to_lab_base(prediction):
    profile = build_profile(prediction, pass_index=0, lab_base_hz=1_000_000,
        dds_reference_hz=25_000_000, scenario="baseline")
    assert [point["setpoint_hz"] for point in profile["points"]] == [999_880, 1_000_080]
    assert [point["doppler_offset_hz"] for point in profile["points"]] == [-120, 80]
    assert profile["settings"]["mapping"].startswith("lab_base_hz + (predicted_satellite_hz - nominal_downlink_hz)")


@pytest.mark.parametrize("scenario,kwargs,expected", [
    ("constant_offset", {"offset_hz": 50}, [999_930, 1_000_130]),
    ("curve_distortion", {"distortion_hz": 40}, [999_840, 1_000_120]),
])
def test_controlled_profiles_apply_hertz_injections(prediction, scenario, kwargs, expected):
    profile = build_profile(prediction, pass_index=0, lab_base_hz=1_000_000,
        dds_reference_hz=25_000_000, scenario=scenario, **kwargs)
    assert [point["setpoint_hz"] for point in profile["points"]] == expected


def test_profile_rejects_pass_longer_than_worker_limit(prediction):
    prediction.results["passes"][0]["set"] = (datetime(2026, 12, 5, tzinfo=timezone.utc) + timedelta(hours=1, seconds=1)).isoformat()
    with pytest.raises(ValueError, match="profile_duration_exceeds_one_hour"):
        build_profile(prediction, pass_index=0, lab_base_hz=1_000_000,
            dds_reference_hz=25_000_000, scenario="baseline")


def test_frequency_uses_raw_count_and_actual_gate_with_quality_flags():
    sample = derive_measurement({"count": 125, "gate_us": 500_000, "overflow": True, "reset": True})
    assert sample["measured_hz"] == 250
    assert sample["quality_flags"] == ["counter_overflow", "device_reset"]


def test_synthetic_output_is_labeled_and_retains_raw_count(prediction):
    profile = build_profile(prediction, pass_index=0, lab_base_hz=1_000_000,
        dds_reference_hz=25_000_000, scenario="baseline")
    result = run_software_synthetic(profile, gate_ms=1000)
    assert result["mode"] == "software_synthetic"
    assert all("software_synthetic" in sample["quality_flags"] for sample in result["raw_counts"])
    assert result["raw_counts"][0]["measured_hz"] == 999_880


def test_serial_decoder_requires_json_object_and_bounds_line_length():
    assert decode_line(b'{"type":"ready"}') == {"type": "ready"}
    with pytest.raises(ValueError, match="serial_message_must_be_object"):
        decode_line(b"[]")
    with pytest.raises(ValueError, match="serial_line_too_long"):
        decode_line(" " * 2049)


def test_hardware_runner_records_devices_commands_raw_counts_and_spanning_gate():
    class FakeSerial:
        def __init__(self, role):
            self.role = role
            self.messages = []
            self.run_id = None

        def write(self, payload):
            import json
            command = json.loads(payload)
            if command["cmd"] == "hello":
                self.messages.append({"type": "ready", "role": self.role,
                    "device_id": f"{self.role}-test", "firmware_version": "test-1",
                    **({"reference_clock_hz": 25_000_000} if self.role == "dds" else {"accumulation_enabled": True})})
            elif command["cmd"] == "start":
                self.run_id = command["run_id"]
                self.messages.append({"type": "started", "ok": True, "device_time_us": 50_000})
            elif command["cmd"] == "set":
                self.messages.append({"type": "set_ack", "seq": command["seq"], "ok": True, "device_time_us": 60_000})
            elif command["cmd"] == "stop" and self.role == "counter":
                self.messages.extend([
                    {"type": "sample", "device_id": "counter-test", "run_id": self.run_id, "seq": 0, "count": 500_000,
                     "gate_start_us": 0, "gate_us": 1_000_000, "device_time_us": 1_000_000,
                     "gap_before_us": 0, "overflow": False,
                     "reset": False, "discontinuity": False, "flags": []},
                    {"type": "sample", "device_id": "counter-test", "run_id": self.run_id, "seq": 1, "count": 500_000,
                     "gate_start_us": 1_005_000, "gate_us": 1_000_000, "device_time_us": 2_005_000,
                     "gap_before_us": 5_000, "overflow": False,
                     "reset": False, "discontinuity": True, "flags": []},
                    {"type": "stopped", "device_time_us": 1_100_000},
                ])

        def readline(self):
            import json
            return (json.dumps(self.messages.pop(0)) + "\n").encode() if self.messages else b""

        def close(self):
            pass

    ports = {}
    def serial_factory(port, *_args, **_kwargs):
        role = "dds" if port == "DDS" else "counter"
        ports[role] = FakeSerial(role)
        return ports[role]

    profile = {"settings": {"dds_reference_hz": 25_000_000}, "points": [
        {"sequence": 0, "offset_seconds": 0, "setpoint_hz": 1000},
        {"sequence": 1, "offset_seconds": 0.5, "setpoint_hz": 1100},
    ]}
    result = run_hardware_profile(profile, dds_port="DDS", counter_port="COUNT", gate_ms=1000,
        serial_factory=serial_factory, sleep=lambda _seconds: None)
    assert result["devices"]["dds"]["device_id"] == "dds-test"
    assert [command["sequence"] for command in result["commands"]] == [0, 1]
    sample = result["raw_counts"][0]
    assert sample["count"] == 500_000 and sample["gate_us"] == 1_000_000
    assert sample["measured_hz"] == 500_000
    assert "gate_spans_setpoint_change" in sample["quality_flags"]
    assert "timing_discontinuity" in result["raw_counts"][1]["quality_flags"]
