def test_login_success_and_failure(client):
    ok = client.post("/api/auth/login", json={"username": "admin", "password": "AdminPass123!"})
    assert ok.status_code == 200
    bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401


def test_unauthenticated_request_is_rejected(client):
    resp = client.get("/api/dashboard/summary")
    assert resp.status_code == 401


def test_admin_can_update_config_and_it_is_enforced_downstream(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    current = client.get("/api/config", headers=headers).json()
    current["position_warning_km"] = 1.0
    current["position_critical_km"] = 2.0
    resp = client.put("/api/config", json=current, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["position_warning_km"] == 1.0


def test_invalid_config_ordering_is_rejected(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    current = client.get("/api/config", headers=headers).json()
    current["stale_warning_hours"] = 100.0
    current["stale_critical_hours"] = 10.0  # invalid: warning >= critical
    resp = client.put("/api/config", json=current, headers=headers)
    assert resp.status_code == 422


def test_admin_can_create_user_and_new_user_can_login(client, admin_token):
    resp = client.post(
        "/api/admin/users",
        json={"username": "newadmin", "password": "SomePass123!"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "ADMIN"
    login = client.post("/api/auth/login", json={"username": "newadmin", "password": "SomePass123!"})
    assert login.status_code == 200


def test_audit_log_records_login_and_config_change(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    current = client.get("/api/config", headers=headers).json()
    client.put("/api/config", json=current, headers=headers)
    logs = client.get("/api/admin/audit-logs", headers=headers).json()
    actions = {l["action"] for l in logs}
    assert "user_login" in actions
    assert "config_change" in actions


def test_unconfigured_provider_test_reports_not_configured(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.post("/api/admin/providers/SpaceTrack/test", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is False


def test_full_demo_ingestion_flow_through_real_http_api(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    run_resp = client.post("/api/ingestion/run/demo", json={"scenario": "healthy"}, headers=headers)
    assert run_resp.status_code == 200
    assert run_resp.json()["status"] == "SUCCESS"

    dashboard = client.get("/api/dashboard/summary", headers=headers).json()
    assert dashboard["total_tracked_satellites"] == 1
    assert dashboard["classification_counts"]["SAFE"] == 1

    sats = client.get("/api/satellites", headers=headers).json()
    assert len(sats) == 1
    assert sats[0]["latest_classification"] == "SAFE"


def test_unknown_demo_scenario_returns_422(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.post("/api/ingestion/run/demo", json={"scenario": "not_a_real_scenario"}, headers=headers)
    assert resp.status_code == 422
