import httpx

from backend.app.main import app


async def test_health_ok() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"]


async def test_cors_allows_frontend_origin_only() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        ok = await client.options(
            "/query",
            headers={"Origin": "http://localhost:3002", "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "content-type"},
        )
        bad = await client.options(
            "/query",
            headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
        )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3002"
    assert "access-control-allow-origin" not in bad.headers


async def test_health_deps_reports_each_dependency(monkeypatch) -> None:
    from backend.app import connectivity

    async def good(_s):
        return "fine"

    async def bad(_s):
        raise ConnectionError("refused")

    async def slow(_s):
        import asyncio

        await asyncio.sleep(30)

    monkeypatch.setattr(connectivity, "PROBES", {"a": good, "b": bad, "c": slow})
    monkeypatch.setattr(connectivity, "TIMEOUT", 0.05)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health/deps")
    body = resp.json()
    assert resp.status_code == 200 and body["status"] == "degraded"
    by = {c["name"]: c for c in body["checks"]}
    assert by["a"]["ok"] and by["a"]["detail"] == "fine"
    assert not by["b"]["ok"] and "refused" in by["b"]["detail"]
    assert not by["c"]["ok"]  # timed out, did not hang the endpoint


async def test_ollama_probe_detects_missing_model(monkeypatch) -> None:
    import pytest

    from backend.app import connectivity
    from backend.app.config import Settings

    class R:
        def __init__(self, names):
            self.names = names

        def raise_for_status(self):
            pass

        def json(self):
            return {"models": [{"name": n} for n in self.names]}

    async def fake_get(models):
        return R(models)

    s = Settings(ollama_model="qwen3:4b")
    monkeypatch.setattr(connectivity, "_http_get", lambda url: fake_get(["qwen3:4b"]))
    assert "ready" in await connectivity.check_ollama(s)
    monkeypatch.setattr(connectivity, "_http_get", lambda url: fake_get(["llama3:8b"]))
    with pytest.raises(RuntimeError, match="ollama pull qwen3:4b"):
        await connectivity.check_ollama(s)


def test_friendly_error_messages() -> None:
    from backend.app.api.agent import friendly_error

    class ResponseError(Exception):  # mirrors ollama's, matched by name + status_code
        status_code = 404

    msg = friendly_error(ResponseError("model not found"))
    assert "isn't available yet" in msg and "ollama pull" in msg
    assert "Can't reach" in friendly_error(ConnectionError("refused"))
    assert "ValueError" in friendly_error(ValueError("boom"))
