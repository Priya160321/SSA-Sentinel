from datetime import datetime, timezone
from app.orbital.propagation import PropagationResult
from app.orbital.comparison import compare_sources, compare_all_available_pairs


def _ok(pos, vel):
    return PropagationResult(success=True, position_km=pos, velocity_km_s=vel,
                              latitude_deg=0, longitude_deg=0, altitude_km=400)


def _fail(err="propagation error"):
    return PropagationResult(success=False, error=err)


def test_identical_positions_give_zero_difference():
    t = datetime.now(timezone.utc)
    a = _ok((7000.0, 0.0, 0.0), (0.0, 7.5, 0.0))
    b = _ok((7000.0, 0.0, 0.0), (0.0, 7.5, 0.0))
    cmp = compare_sources("CelesTrak", a, "N2YO", b, t)
    assert cmp.comparable
    assert cmp.position_difference_km == 0.0
    assert cmp.velocity_difference_km_s == 0.0


def test_known_offset_gives_exact_euclidean_distance():
    t = datetime.now(timezone.utc)
    a = _ok((7000.0, 0.0, 0.0), (0.0, 7.5, 0.0))
    b = _ok((7000.0, 3.0, 4.0), (0.0, 7.5, 0.0))  # 3-4-5 triangle
    cmp = compare_sources("CelesTrak", a, "N2YO", b, t)
    assert cmp.position_difference_km == 5.0


def test_failed_source_is_not_fabricated_into_a_comparison():
    t = datetime.now(timezone.utc)
    a = _ok((7000.0, 0.0, 0.0), (0.0, 7.5, 0.0))
    b = _fail("SGP4 error 6: satellite has decayed")
    cmp = compare_sources("CelesTrak", a, "N2YO", b, t)
    assert cmp.comparable is False
    assert cmp.position_difference_km is None
    assert "decayed" in cmp.reason


def test_single_source_produces_no_comparisons():
    t = datetime.now(timezone.utc)
    props = {"CelesTrak": _ok((7000.0, 0.0, 0.0), (0.0, 7.5, 0.0))}
    result = compare_all_available_pairs(props, t)
    assert result == []


def test_three_sources_produce_three_pairwise_comparisons():
    t = datetime.now(timezone.utc)
    props = {
        "CelesTrak": _ok((7000.0, 0.0, 0.0), (0.0, 7.5, 0.0)),
        "SpaceTrack": _ok((7001.0, 0.0, 0.0), (0.0, 7.5, 0.0)),
        "N2YO": _ok((7000.0, 1.0, 0.0), (0.0, 7.6, 0.0)),
    }
    result = compare_all_available_pairs(props, t)
    assert len(result) == 3
    pairs = {(c.source_a, c.source_b) for c in result}
    assert pairs == {("CelesTrak", "N2YO"), ("CelesTrak", "SpaceTrack"), ("N2YO", "SpaceTrack")}
