"""Health endpoints are unauthenticated and at the root path."""
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"


async def test_ready(client):
    resp = await client.get("/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] in ("ok", "ready")


async def test_api_root_404(client):
    resp = await client.get("/")
    assert resp.status_code in (404, 200)
