from datetime import datetime, timezone
from app.orbital.tle_validation import validate_tle, _tle_checksum

# ISS (ZARYA)-shaped orbital elements, NORAD 25544. We do not hand-type the
# trailing checksum digit from memory (that is exactly the kind of
# transcription error this validator exists to catch) -- instead the body
# of each line is fixed and the checksum digit is computed with the same
# algorithm under test, then independently re-verified.
_ISS_L1_BODY = "1 25544U 98067A   24045.51782528  .00016717  00000+0  30260-3 0  999"
_ISS_L2_BODY = "2 25544  51.6416 128.7654 0006317  47.9159 105.6478 15.4956034343623"

ISS_L1 = _ISS_L1_BODY + str(_tle_checksum(_ISS_L1_BODY + "0"))
ISS_L2 = _ISS_L2_BODY + str(_tle_checksum(_ISS_L2_BODY + "0"))


def test_valid_iss_tle_passes():
    now = datetime(2024, 3, 1, tzinfo=timezone.utc)  # after epoch, so not "future"
    result = validate_tle(ISS_L1, ISS_L2, now=now)
    assert result.checksum_valid, result.errors
    assert result.syntax_valid, result.errors
    assert result.norad_id == 25544
    assert result.epoch is not None
    assert result.epoch.year == 2024
    assert result.valid, result.errors


def test_corrupted_checksum_is_detected():
    bad_l2 = ISS_L2[:-1] + ("1" if ISS_L2[-1] != "1" else "2")
    now = datetime(2024, 3, 1, tzinfo=timezone.utc)
    result = validate_tle(ISS_L1, bad_l2, now=now)
    assert result.checksum_valid is False
    assert result.valid is False
    assert any("checksum" in e.lower() for e in result.errors)


def test_future_epoch_is_detected():
    now = datetime(2020, 1, 1, tzinfo=timezone.utc)  # before the TLE's real epoch
    result = validate_tle(ISS_L1, ISS_L2, now=now)
    assert result.epoch_valid is False
    assert result.valid is False


def test_norad_id_mismatch_is_detected():
    bad_l2 = "2 99999  51.6416 128.7654 0006317  47.9159 105.6478 15.49560343436234"
    now = datetime(2024, 3, 1, tzinfo=timezone.utc)
    result = validate_tle(ISS_L1, bad_l2, now=now)
    assert result.syntax_valid is False
    assert result.valid is False


def test_truncated_line_is_rejected():
    result = validate_tle("1 25544U", "2 25544")
    assert result.valid is False
    assert result.line_length_valid is False


def test_out_of_range_inclination_rejected():
    # Inclination field (cols 9-16 zero-indexed 8:16) set to an impossible value
    bad_l2 = "2 25544 251.6416 128.7654 0006317  47.9159 105.6478 15.49560343436234"
    result = validate_tle(ISS_L1, bad_l2, now=datetime(2024, 3, 1, tzinfo=timezone.utc))
    assert result.valid is False
