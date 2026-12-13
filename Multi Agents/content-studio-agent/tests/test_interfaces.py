"""The REST API, the MCP server and the web app are thin layers over the same core."""

import asyncio
import pytest
from fastapi.testclient import TestClient

@pytest.fixture(scope="module")
def c():
    """One client for the module: the MCP session manager starts once per process."""
    from server.main import app

    with TestClient(app, base_url="http://127.0.0.1:8000") as tc:
        yield tc


def test_rest_assign_and_rule_errors(c):
    assert c.get("/health").json()["mock"] is True
    run = c.post("/api/runs", json={"topic": "BBMP desilting of stormwater drains", "domain": "civic"}).json()
    r = c.get(f"/api/runs/{run['id']}").json()
    assert r["state"] == "awaiting_approval"  # wait=true runs the agents inside the request
    assert c.post(f"/api/runs/{r['id']}/approve", json={}).status_code == 409
    assert c.post("/api/runs", json={"topic": "BBMP drains", "domain": "sports"}).status_code == 422
    assert c.get("/api/runs/r-nope").status_code == 404


def test_rest_token(c, monkeypatch):
    monkeypatch.setenv("CONTENT_STUDIO_API_TOKEN", "s3cret")
    assert c.get("/api/runs").status_code == 401
    assert c.get("/api/runs", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert c.post("/mcp/", json={}).status_code == 401


def test_mcp_tools_listed_and_callable():
    from server.mcp_server import mcp

    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"assign_story", "get_story", "approve_story", "rework_story", "kill_story", "acknowledge_flag", "list_failures"} <= names
    out = asyncio.run(mcp.call_tool("assign_story", {"topic": "Namma Metro purple line delays", "domain": "transport"}))
    assert "awaiting_approval" in str(out)


def test_mcp_over_http(c):
    h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    assert c.post("/mcp/", json=init, headers=h).status_code == 200
    res = c.post("/mcp/", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=h | {"MCP-Protocol-Version": "2025-06-18"})
    assert res.status_code == 200 and "approve_story" in res.text


def test_rest_split_create_and_process(c):
    run = c.post("/api/runs?wait=false", json={"topic": "BBMP desilting of stormwater drains", "domain": "civic"}).json()
    assert run["state"] == "assigned"
    done = c.post(f"/api/runs/{run['id']}/process").json()
    assert done["state"] == "awaiting_approval"
    assert c.post(f"/api/runs/{run['id']}/process").status_code == 409  # already processed


def test_password_login_cookie(c, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    st = c.get("/api/auth/status").json()
    assert st["password_required"] and not st["authed"]
    assert c.get("/api/runs").status_code == 401
    assert c.post("/api/auth/login", json={"password": "nope"}).status_code == 401
    assert c.post("/api/auth/login", json={"password": "open-sesame"}).status_code == 200
    assert c.get("/api/runs").status_code == 200  # the cookie is now on the client
    assert c.get("/api/auth/status").json()["authed"]
    c.post("/api/auth/logout")
    assert c.get("/api/runs").status_code == 401
    c.cookies.clear()


def test_server_key_without_password_is_refused(c, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_server")
    assert c.get("/api/runs").status_code == 503
    monkeypatch.setenv("APP_PASSWORD", "pw")
    assert c.get("/api/runs").status_code == 401


def test_session_key_header_reaches_endpoint(c, monkeypatch):
    from server import main

    seen = {}
    monkeypatch.setattr(main.service, "list_runs", lambda *a, **k: seen.setdefault("src", main.get_settings().groq_key_source) and [])
    c.get("/api/runs", headers={"X-Groq-Key": "gsk_mine"})
    assert seen["src"] == "session"
    seen.clear()
    c.get("/api/runs")
    assert not seen or seen["src"] == ""


def test_new_control_room_endpoints(c):
    assert c.get("/api/evals/latest").status_code == 200
    assert c.get("/api/lessons").status_code == 200
    assert c.post("/api/lessons/l-nope/retire", json={}).status_code == 404
    assert c.post("/api/failures/f-nope/dismiss").status_code == 404


def test_opik_rest_calls(monkeypatch):
    """Tracing goes to Opik's REST API with plain httpx, and never raises."""
    from content_studio import tracing

    monkeypatch.setenv("OPIK_API_KEY", "k")
    monkeypatch.setenv("OPIK_WORKSPACE", "ws")
    sent = []

    class R:
        status_code = 200

    monkeypatch.setattr(tracing.httpx, "request", lambda m, url, **kw: sent.append((m, url, kw)) or R())
    t = tracing.Trace("story", "r-1", {"topic": "x"}, {})
    t.span("writer", "m", {"a": 1}, {"b": 2}, 3, 4, [])
    t.end({"ok": True})
    tracing.log_decision(t.id, "approve", "fine")
    assert [(m, u.split("api/")[1]) for m, u, _ in sent] == [
        ("POST", "v1/private/traces/batch"), ("POST", "v1/private/spans/batch"), ("PUT", "v1/private/traces/feedback-scores")]
    assert sent[0][2]["headers"]["Authorization"] == "k" and sent[0][2]["headers"]["Comet-Workspace"] == "ws"
    assert sent[1][2]["json"]["spans"][0]["trace_id"] == t.id
    monkeypatch.setattr(tracing.httpx, "request", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    t.end({})  # a failing call is swallowed
