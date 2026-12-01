from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.config import get_settings


def _project(client, auth, name):
    response = client.post("/api/sites", headers=auth, json={"name": name, "url": "https://portfolio.example/"})
    assert response.status_code == 201
    return f"/api/sites/{response.json()['id']}/competitors"


def test_portfolio_accepts_50_competitors_and_preserves_existing_after_lowering_limit(client, auth, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "max_competitors_per_site", 50)
    path = _project(client, auth, "Portfolio: capacity")
    for index in range(50):
        response = client.post(path, headers=auth, json={"url": f"https://example.net/company/{index}"})
        assert response.status_code == 201
    over = client.post(path, headers=auth, json={"url": "https://example.net/company/50"})
    assert over.status_code == 400 and "50 Wettbewerber" in over.json()["detail"]
    monkeypatch.setattr(settings, "max_competitors_per_site", 10)
    result = client.get(path, headers=auth).json()
    assert result["competitor_limit"] == 10 and len(result["competitors"]) == 50
    first = client.get(f"{path}/portfolio", headers=auth, params={"per_page": 17}).json()
    last = client.get(f"{path}/portfolio", headers=auth, params={"per_page": 17, "page": 3}).json()
    assert first["used"] == first["total"] == 50 and first["limit"] == 10
    assert len(first["items"]) == 17 and len(last["items"]) == 16
    assert not {row["id"] for row in first["items"]} & {row["id"] for row in last["items"]}
    filtered = client.get(f"{path}/portfolio", headers=auth, params={"q": "/company/49", "order": "name"}).json()
    assert filtered["total"] == 1 and filtered["used"] == 50
    assert client.get(f"{path}/portfolio", headers=auth, params={"q": "%"}).json()["total"] == 0


def test_parallel_requests_cannot_overfill_last_portfolio_slot(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_competitors_per_site", 1)
    path = _project(client, auth, "Portfolio: concurrent requests")
    gate = Barrier(2)

    def create(index):
        gate.wait(timeout=5)
        return client.post(path, headers=auth, json={"url": f"https://example.net/company/{index}"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [201, 400]
    assert len(client.get(path, headers=auth).json()["competitors"]) == 1
