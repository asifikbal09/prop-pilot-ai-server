from httpx import AsyncClient


async def test_app_health(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "app": "PropPilot AI"}


async def test_db_health_reports_postgres_and_pgvector(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health/db")
    assert res.status_code == 200
    body = res.json()
    assert body["database"] == "connected"
    assert body["version"]
    assert body["has_vector"] is True
