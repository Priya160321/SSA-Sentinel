import pytest
import respx
import httpx

from app.providers.celestrak import CelesTrakProvider
from app.providers.spacetrack import SpaceTrackProvider
from app.providers.n2yo import N2YOProvider
from app.providers.config import SpaceTrackConfig, N2YOConfig
from tests.test_tle_validation import ISS_L1, ISS_L2


@pytest.mark.asyncio
@respx.mock
async def test_celestrak_success_parses_tle():
    respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        return_value=httpx.Response(200, text=f"ISS (ZARYA)\n{ISS_L1}\n{ISS_L2}\n")
    )
    provider = CelesTrakProvider()
    result = await provider.fetch_tles([25544])
    assert result.success
    assert len(result.records) == 1
    assert result.records[0].norad_id == 25544
    assert result.records[0].line1 == ISS_L1


@pytest.mark.asyncio
@respx.mock
async def test_celestrak_unknown_satellite_is_skipped_not_fatal():
    respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        return_value=httpx.Response(200, text="No GP data found")
    )
    provider = CelesTrakProvider()
    result = await provider.fetch_tles([99999999])
    assert result.success  # provider itself didn't fail
    assert result.records == []  # but no record for the unknown satellite


@pytest.mark.asyncio
@respx.mock
async def test_celestrak_connection_failure_is_reported_not_raised():
    respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        side_effect=httpx.ConnectError("connection refused")
    )
    provider = CelesTrakProvider()
    result = await provider.fetch_tles([25544])
    assert result.success is False
    assert result.error is not None


@pytest.mark.asyncio
@respx.mock
async def test_celestrak_fetches_omm_json_and_preserves_response_bytes():
    body = b'[{"OBJECT_ID":"2024-001A","NORAD_CAT_ID":"100001"}]'
    route = respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        return_value=httpx.Response(200, content=body)
    )
    records = await CelesTrakProvider().fetch_omm(["100001"])
    assert route.calls[0].request.url.params["FORMAT"] == "json"
    assert records[0].object_id == "100001"
    assert records[0].payload == body


@pytest.mark.asyncio
async def test_spacetrack_unconfigured_reports_cleanly_without_network_call():
    provider = SpaceTrackProvider(config=SpaceTrackConfig(username="", password=""))
    result = await provider.fetch_tles([25544])
    assert result.success is False
    assert "not configured" in result.error


@pytest.mark.asyncio
@respx.mock
async def test_spacetrack_success_parses_paired_lines():
    respx.post("https://www.space-track.org/ajaxauth/login").mock(return_value=httpx.Response(200))
    respx.get(url__startswith="https://www.space-track.org/basicspacedata/query").mock(
        return_value=httpx.Response(200, text=f"{ISS_L1}\n{ISS_L2}\n")
    )
    provider = SpaceTrackProvider(config=SpaceTrackConfig(username="u", password="p"))
    result = await provider.fetch_tles([25544])
    assert result.success
    assert len(result.records) == 1
    assert result.records[0].norad_id == 25544


@pytest.mark.asyncio
@respx.mock
async def test_spacetrack_bad_credentials_reported_gracefully():
    respx.post("https://www.space-track.org/ajaxauth/login").mock(return_value=httpx.Response(401))
    provider = SpaceTrackProvider(config=SpaceTrackConfig(username="bad", password="bad"))
    result = await provider.fetch_tles([25544])
    assert result.success is False
    assert result.error is not None


@pytest.mark.asyncio
async def test_n2yo_unconfigured_reports_cleanly():
    provider = N2YOProvider(config=N2YOConfig(api_key=""))
    result = await provider.fetch_tles([25544])
    assert result.success is False
    assert "not configured" in result.error


@pytest.mark.asyncio
@respx.mock
async def test_n2yo_success_parses_json_tle():
    respx.get("https://api.n2yo.com/rest/v1/satellite/tle/25544").mock(
        return_value=httpx.Response(200, json={
            "info": {"satname": "SPACE STATION"},
            "tle": f"{ISS_L1}\r\n{ISS_L2}",
        })
    )
    provider = N2YOProvider(config=N2YOConfig(api_key="testkey"))
    result = await provider.fetch_tles([25544])
    assert result.success
    assert len(result.records) == 1
    assert result.records[0].satellite_name == "SPACE STATION"


@pytest.mark.asyncio
@respx.mock
async def test_one_provider_failing_does_not_affect_another(monkeypatch):
    """Spec section 8: provider failure must not break the system --
    demonstrated here at the provider layer: CelesTrak succeeding and
    N2YO failing are fully independent outcomes."""
    respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        return_value=httpx.Response(200, text=f"ISS (ZARYA)\n{ISS_L1}\n{ISS_L2}\n")
    )
    respx.get("https://api.n2yo.com/rest/v1/satellite/tle/25544").mock(
        side_effect=httpx.ConnectTimeout("timed out")
    )
    celestrak = CelesTrakProvider()
    n2yo = N2YOProvider(config=N2YOConfig(api_key="testkey"))

    r1 = await celestrak.fetch_tles([25544])
    r2 = await n2yo.fetch_tles([25544])

    assert r1.success is True
    assert r2.success is False
