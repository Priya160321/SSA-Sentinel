import json

import httpx
import respx

from tests.test_orbital_records import fixture_omm


def test_orbital_api_archives_raw_history_and_freezes_pass_inputs(client, admin_token):
    raw = json.dumps(fixture_omm(), separators=(",", ":"))
    headers = {"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"}
    response = client.post("/api/orbital/records/omm", content=raw, headers=headers)
    assert response.status_code == 201, response.text
    record = response.json()[0]
    assert record["object_id"] == "25544"
    assert record["raw_response_available"] is True
    assert record["epoch"].endswith("+00:00")

    duplicate = client.post("/api/orbital/records/omm", content=raw, headers=headers).json()[0]
    assert duplicate["id"] == record["id"]
    assert len(duplicate["retrievals"]) == 2
    fetched = client.get(f"/api/orbital/records/{record['id']}/raw", headers=headers)
    assert fetched.content == raw.encode()

    station = client.post("/api/orbital/stations", headers=headers, json={
        "name": "API station", "latitude_deg": 0, "longitude_deg": 0, "altitude_m": 0,
    })
    assert station.status_code == 201, station.text
    prediction = client.post("/api/orbital/predictions", headers=headers, json={
        "record_id": record["id"], "station_id": station.json()["id"],
        "start": "2024-02-14T12:00:00Z", "end": "2024-02-14T18:00:00Z",
        "nominal_downlink_hz": 145800000, "minimum_elevation_deg": 0, "sample_seconds": 30,
        "transmitter_reference": "ISS published VHF downlink",
    })
    assert prediction.status_code == 201, prediction.text
    saved = prediction.json()
    assert saved["inputs"]["record_fingerprint"] == record["fingerprint"]
    assert saved["inputs"]["station"]["longitude_deg"] == 0
    assert saved["inputs"]["transmitter_reference"] == "ISS published VHF downlink"
    assert saved["results"]["passes"]


@respx.mock
def test_celestrak_fetch_is_cached_and_enforces_request_cooldown(client, admin_token):
    source = fixture_omm()
    source["NORAD_CAT_ID"] = "100001"
    body = json.dumps([source], separators=(",", ":")).encode()
    route = respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        return_value=httpx.Response(200, content=body)
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {"object_ids": ["100001"]}
    first = client.post("/api/orbital/records/fetch/celestrak", json=payload, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()[0]["object_id"] == "100001"
    second = client.post("/api/orbital/records/fetch/celestrak", json=payload, headers=headers)
    assert second.status_code == 200, second.text
    assert len(route.calls) == 1
    assert client.get("/api/providers", headers=headers).json()[0]["provider"] == "CelesTrak"


@respx.mock
def test_failed_celestrak_attempt_is_throttled(client, admin_token):
    route = respx.get("https://celestrak.org/NORAD/elements/gp.php").mock(
        side_effect=httpx.ConnectError("offline")
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = {"object_ids": ["100001"]}
    first = client.post("/api/orbital/records/fetch/celestrak", json=payload, headers=headers)
    assert first.status_code == 502
    second = client.post("/api/orbital/records/fetch/celestrak", json=payload, headers=headers)
    assert second.status_code == 429
    assert len(route.calls) == 1
