import json
from datetime import UTC, datetime, timedelta

from app.config import get_settings

VALID_STATUS = {
    "schema_version": 1,
    "generated_at": "2099-12-01T12:00:00Z",
    "deployment": {
        "deployed_commit": "69efee6",
        "deployed_image_id": "sha256:" + "a" * 64,
        "phase": "healthy",
        "update_available": False,
    },
    "backup": {
        "integrity": "verified",
        "last_success_at": "2099-12-01T11:00:00Z",
        "size_bytes": 1024,
    },
    "components": {
        "postgres": "healthy",
        "searxng": "available",
        "chromium": "smoke_test_passed",
        "ollama": "unknown",
    },
}


def test_maintenance_status_is_admin_only_and_allowlisted(client, auth, monkeypatch, tmp_path):
    path = tmp_path / "maintenance-status.json"
    path.write_text(json.dumps(VALID_STATUS), encoding="utf-8")
    monkeypatch.setattr(get_settings(), "maintenance_status_file", str(path))
    monkeypatch.setattr(get_settings(), "allow_registration", True)

    normal = client.post("/api/auth/register", json={"email": "maintenance@example.com", "password": "password-long"})
    assert normal.status_code in (201, 409)
    login = client.post("/api/auth/login", json={"email": "maintenance@example.com", "password": "password-long"})
    if normal.status_code == 201:
        normal_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    else:
        normal_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/api/admin/maintenance/status", headers=normal_headers).status_code == 403

    response = client.get("/api/admin/maintenance/status", headers=auth)
    assert response.status_code == 200
    payload = response.json()
    assert payload["available"] is True
    assert payload["fresh"] is False and payload["reason"] == "future"
    assert payload["status"]["deployment"]["phase"] == "healthy"
    assert payload["status"]["components"]["postgres"] == "healthy"


def test_maintenance_status_rejects_corrupt_and_too_large_files(client, auth, monkeypatch, tmp_path):
    path = tmp_path / "maintenance-status.json"
    monkeypatch.setattr(get_settings(), "maintenance_status_file", str(path))

    path.write_text("{not json", encoding="utf-8")
    invalid = client.get("/api/admin/maintenance/status", headers=auth)
    assert invalid.status_code == 200
    assert invalid.json()["reason"] == "invalid"

    path.write_text("x" * 65_537, encoding="utf-8")
    large = client.get("/api/admin/maintenance/status", headers=auth)
    assert large.status_code == 200
    assert large.json()["reason"] == "too_large"


def test_maintenance_status_flags_staleness_and_rejects_sensitive_strings(client, auth, monkeypatch, tmp_path):
    path = tmp_path / "maintenance-status.json"
    monkeypatch.setattr(get_settings(), "maintenance_status_file", str(path))
    route = "/api/admin/maintenance/status"
    assert client.get(route, headers=auth).json()["reason"] == "missing"

    for hours, expected in ((1, "ok"), (25, "stale")):
        payload = {**VALID_STATUS, "generated_at": (datetime.now(UTC) - timedelta(hours=hours)).isoformat()}
        path.write_text(json.dumps(payload), encoding="utf-8")
        status = client.get(route, headers=auth).json()
        assert status["reason"] == expected

    for deployment in (
        {**VALID_STATUS["deployment"], "deployed_commit": "private-token-marker"},
        {**VALID_STATUS["deployment"], "secret": "private-token-marker"},
        {**VALID_STATUS["deployment"], "checked_at": "private-token-marker"},
    ):
        path.write_text(json.dumps({**VALID_STATUS, "deployment": deployment}), encoding="utf-8")
        response = client.get(route, headers=auth)
        assert response.json()["reason"] == "invalid" and "private-token-marker" not in response.text
