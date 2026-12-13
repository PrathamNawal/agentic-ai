"""The REST API, the MCP server and the Streamlit app are thin layers over the same core."""

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


@pytest.fixture(scope="module")
def c():
    """One client for the module: the MCP session manager starts once per process."""
    from api.main import app

    with TestClient(app, base_url="http://127.0.0.1:8000") as tc:
        yield tc


def test_rest_assign_and_rule_errors(c):
    assert c.get("/health").json()["mock"] is True
    run = c.post("/api/runs", json={"topic": "BBMP desilting of stormwater drains", "domain": "civic"}).json()
    r = c.get(f"/api/runs/{run['id']}").json()
    assert r["state"] == "awaiting_approval"  # background task ran
    assert c.post(f"/api/runs/{r['id']}/approve", json={}).status_code == 409
    assert c.post("/api/runs", json={"topic": "BBMP drains", "domain": "sports"}).status_code == 422
    assert c.get("/api/runs/r-nope").status_code == 404


def test_rest_token(c, monkeypatch):
    monkeypatch.setenv("CONTENT_STUDIO_API_TOKEN", "s3cret")
    assert c.get("/api/runs").status_code == 401
    assert c.get("/api/runs", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert c.post("/mcp/", json={}).status_code == 401


def test_mcp_tools_listed_and_callable():
    from api.mcp_server import mcp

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


def test_streamlit_app_renders():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("Demo mode" in i.value for i in at.info)


def test_cloud_entry_point_matches_and_renders():
    from streamlit.testing.v1 import AppTest

    root = Path(__file__).resolve().parents[3]
    deploy = root / "deploy" / "content-studio"
    strip = lambda p: [l for l in p.read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert strip(deploy / "requirements.txt") == strip(Path(APP).parent / "requirements.txt"), "keep both requirements files in sync"
    at = AppTest.from_file(str(deploy / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception


def test_groq_key_from_the_session_turns_on_real_agents(monkeypatch):
    from content_studio import config

    monkeypatch.delenv("CONTENT_STUDIO_MOCK")
    assert config.get_settings().mock and config.get_settings().groq_key_source == ""
    config.use_session_groq_key("gsk_test")
    try:
        s = config.get_settings()
        assert not s.mock and s.groq_key_source == "session" and s.groq_api_key == "gsk_test"
    finally:
        config.use_session_groq_key(None)
    assert config.get_settings().mock


def test_app_is_open_without_password_when_no_server_key(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.delenv("CONTENT_STUDIO_MOCK")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and not at.error
    assert any("Desk" in t.value for t in at.title)
    assert any(i.placeholder == "gsk_..." for i in at.sidebar.text_input)


def test_app_needs_password_when_the_server_holds_a_key(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.delenv("CONTENT_STUDIO_MOCK")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_server")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert any("APP_PASSWORD" in e.value for e in at.error)
