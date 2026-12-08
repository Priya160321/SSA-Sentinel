from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone

from app.lab.profiles import derive_measurement


class HardwareRunError(RuntimeError):
    def __init__(self, message: str, partial: dict):
        super().__init__(message)
        self.partial = partial


def decode_line(raw: bytes | str) -> dict:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="strict")
    if len(raw) > 2048:
        raise ValueError("serial_line_too_long")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("serial_message_must_be_object")
    return value


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_hardware_profile(profile: dict, *, dds_port: str, counter_port: str, gate_ms: int,
                         serial_factory=None, sleep=time.sleep, monotonic=time.monotonic) -> dict:
    if not dds_port or not counter_port or dds_port == counter_port:
        raise ValueError("two_distinct_serial_ports_required")
    if not 10 <= gate_ms <= 10_000:
        raise ValueError("gate_ms_out_of_range")
    if serial_factory is None:
        try:
            import serial
        except ImportError as exc:
            raise RuntimeError("pyserial is required for hardware jobs") from exc
        serial_factory = serial.Serial

    result = {"mode": "lab_hardware_simulation", "started_at": _utc_now(), "finished_at": None,
        "devices": {}, "commands": [], "raw_counts": [], "raw_messages": [], "quality_flags": []}
    dds = counter = None
    def write(port, message):
        port.write((json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8"))

    def read_message(port, deadline, *, collect_counter=False, predicate=None):
        while monotonic() < deadline:
            raw = port.readline()
            if not raw:
                continue
            arrival = {"host_arrival_at": _utc_now(), "host_monotonic_s": monotonic(),
                       "raw_line": raw.decode("utf-8", errors="replace").rstrip("\r\n")}
            try:
                message = decode_line(raw)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                result["raw_messages"].append({**arrival, "parse_error": str(exc)})
                continue
            if collect_counter and message.get("type") == "sample":
                result["raw_counts"].append({**arrival, **message})
            if predicate is None or predicate(message):
                return message, arrival
            result["raw_messages"].append({**arrival, "message": message})
        raise TimeoutError("serial_device_response_timeout")

    try:
        dds = serial_factory(dds_port, 115200, timeout=0.1, write_timeout=2)
        counter = serial_factory(counter_port, 115200, timeout=0.1, write_timeout=2)
        write(dds, {"cmd": "hello"})
        dds_ready, dds_ready_at = read_message(dds, monotonic() + 5, predicate=lambda m: m.get("type") == "ready")
        write(counter, {"cmd": "hello"})
        counter_ready, counter_ready_at = read_message(counter, monotonic() + 5,
            collect_counter=True, predicate=lambda m: m.get("type") == "ready")
        for device in (dds_ready, counter_ready):
            if not device.get("device_id") or not device.get("firmware_version"):
                raise ValueError("serial_device_identity_missing")
        if dds_ready.get("role") != "dds" or counter_ready.get("role") != "counter":
            raise ValueError("serial_device_role_mismatch")
        expected_clock = float(profile["settings"]["dds_reference_hz"])
        if not math.isclose(float(dds_ready.get("reference_clock_hz", float("nan"))), expected_clock,
                            rel_tol=0, abs_tol=0.5):
            raise ValueError("dds_reference_clock_mismatch")
        if counter_ready.get("accumulation_enabled") is not True:
            raise ValueError("counter_accumulation_unavailable")
        result["devices"] = {"dds": {"device_id": dds_ready["device_id"],
                "firmware_version": dds_ready["firmware_version"], "reference_clock_hz": expected_clock,
                "ready_at": dds_ready_at["host_arrival_at"]},
            "counter": {"device_id": counter_ready["device_id"],
                "firmware_version": counter_ready["firmware_version"], "ready_at": counter_ready_at["host_arrival_at"]}}

        run_id = f"lab-{int(monotonic() * 1_000_000)}"
        write(counter, {"cmd": "start", "run_id": run_id, "gate_ms": gate_ms})
        start_ack, start_ack_at = read_message(counter, monotonic() + 5, collect_counter=True,
            predicate=lambda m: m.get("type") == "started")
        if not isinstance(start_ack.get("device_time_us"), int):
            raise ValueError("counter_start_clock_missing")
        profile_start = monotonic()
        commands = []
        for point in profile["points"]:
            due = profile_start + float(point["offset_seconds"])
            while monotonic() < due:
                sleep(min(0.02, due - monotonic()))
            sent_at = _utc_now()
            sent_mono = monotonic()
            write(dds, {"cmd": "set", "seq": point["sequence"], "frequency_hz": point["setpoint_hz"]})
            ack, arrival = read_message(dds, monotonic() + 3, predicate=lambda m, seq=point["sequence"]:
                m.get("type") == "set_ack" and m.get("seq") == seq)
            if not ack.get("ok") or not isinstance(ack.get("device_time_us"), int):
                raise ValueError("dds_setpoint_not_acknowledged")
            command = {"cmd": "set", "seq": point["sequence"], "frequency_hz": point["setpoint_hz"]}
            commands.append({"sequence": point["sequence"], "frequency_hz": point["setpoint_hz"],
                "sent_at": sent_at, "host_monotonic_s": sent_mono, "device_time_us": ack["device_time_us"],
                "acknowledged_at": arrival["host_arrival_at"], "acknowledged": True,
                "raw_command": command, "acknowledgement": ack, "acknowledgement_line": arrival["raw_line"]})
            result["commands"] = commands

        last_due = profile_start + float(profile["points"][-1]["offset_seconds"])
        sleep(max(0, last_due + gate_ms / 1000 - monotonic()))
        write(counter, {"cmd": "stop", "run_id": run_id})
        read_message(counter, monotonic() + 5, collect_counter=True, predicate=lambda m: m.get("type") == "stopped")

        previous_seq = None
        previous_device_time = None
        counter_start_offset = profile_start - start_ack_at["host_monotonic_s"]
        for raw_sample in result["raw_counts"]:
            if raw_sample.get("run_id") != run_id:
                raw_sample.setdefault("flags", []).append("unexpected_run_id")
            sequence = raw_sample.get("seq")
            flags = list(raw_sample.get("flags") or [])
            if raw_sample.get("device_id") != result["devices"]["counter"]["device_id"]:
                flags.append("unexpected_device_id")
            if previous_seq is not None and sequence != previous_seq + 1:
                flags.append("sequence_gap")
                if isinstance(sequence, int) and sequence <= previous_seq:
                    flags.append("device_reset")
            previous_seq = sequence if isinstance(sequence, int) else previous_seq
            device_time = raw_sample.get("device_time_us")
            if isinstance(device_time, int) and previous_device_time is not None and device_time <= previous_device_time:
                flags.extend(("device_reset", "timing_discontinuity"))
            previous_device_time = device_time if isinstance(device_time, int) else previous_device_time
            if raw_sample.get("gap_before_us", 0) > 0:
                flags.append("timing_discontinuity")
            start_us = raw_sample.get("gate_start_us")
            gate_us = raw_sample.get("gate_us")
            if isinstance(start_us, int) and isinstance(gate_us, int):
                gate_start_s = counter_start_offset + (start_us - start_ack["device_time_us"]) / 1_000_000
                gate_end_s = gate_start_s + gate_us / 1_000_000
                for command in commands:
                    command_s = command["host_monotonic_s"] - profile_start
                    if gate_start_s < command_s < gate_end_s:
                        flags.append("gate_spans_setpoint_change")
                        break
                midpoint = (gate_start_s + gate_end_s) / 2
                expected = profile["points"][0]["setpoint_hz"]
                for point in profile["points"]:
                    if point["offset_seconds"] <= midpoint:
                        expected = point["setpoint_hz"]
                    else:
                        break
                raw_sample["expected_setpoint_hz"] = expected
            raw_sample["flags"] = flags
            raw_sample.update(derive_measurement(raw_sample))
        if not result["raw_counts"]:
            result["quality_flags"].append("no_counter_samples")
        result["counter_start_ack"] = start_ack
        result["timing_note"] = "Separate device clocks are mapped from host serial acknowledgements; USB latency is not calibrated."
        result["finished_at"] = _utc_now()
        return result
    except Exception as exc:
        for port, message in ((dds, {"cmd": "stop"}), (counter, {"cmd": "stop"})):
            if port is not None:
                try:
                    write(port, message)
                except Exception:
                    pass
        result["error"] = str(exc)
        result["finished_at"] = _utc_now()
        raise HardwareRunError(str(exc), result) from exc
    finally:
        for port in (dds, counter):
            if port is not None:
                try:
                    port.close()
                except Exception:
                    pass
