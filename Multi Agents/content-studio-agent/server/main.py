"""REST API and MCP server for Content Studio, in one FastAPI app.

    uvicorn server.main:app --port 8000        (run from the content-studio-agent folder)

REST lives under /api, the MCP server (streamable HTTP) at /mcp, and both call
content_studio.service, the same core API the web app uses. The web app signs in
with APP_PASSWORD (a signed cookie); scripts and MCP clients can use
CONTENT_STUDIO_API_TOKEN as "Authorization: Bearer <token>". With a server-side
Groq key and neither set, the API refuses to run. A person's own Groq key comes
in the X-Groq-Key header and is used for that request only.
For an MCP client that only speaks stdio, run `python -m server.mcp_stdio`.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import sys
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from content_studio import service  # noqa: E402
from content_studio.config import DOMAINS, get_settings, use_session_groq_key  # noqa: E402
from content_studio.harness import InvalidEdit  # noqa: E402
from content_studio.state import MAX_REWORKS, TransitionError  # noqa: E402

from mcp.server.transport_security import TransportSecuritySettings  # noqa: E402

from .mcp_server import mcp  # noqa: E402


COOKIE = "cs_session"
SESSION_SECONDS = 12 * 3600


def _bearer_ok(header: str | None) -> bool:
    token = get_settings().api_token
    return bool(token) and bool(header) and hmac.compare_digest(header.encode(), f"Bearer {token}".encode())


def _sign(expires: int) -> str:
    s = get_settings()
    key = hashlib.sha256(f"cs|{s.app_password}|{s.api_token}".encode()).digest()
    return hmac.new(key, str(expires).encode(), hashlib.sha256).hexdigest()


def make_cookie() -> str:
    exp = int(time.time()) + SESSION_SECONDS
    return f"{exp}.{_sign(exp)}"


def _cookie_ok(value: str | None) -> bool:
    if not value or not get_settings().app_password:
        return False
    exp, _, sig = value.partition(".")
    try:
        return int(exp) > time.time() and hmac.compare_digest(sig.encode(), _sign(int(exp)).encode())
    except ValueError:
        return False


def _gate(headers, cookies) -> tuple[bool, int, str]:
    """(allowed, status, message). Protected when a password or token is set; open only if there is no server Groq key."""
    s = get_settings()
    if s.app_password or s.api_token:
        if _bearer_ok(headers.get("authorization")) or _cookie_ok(cookies.get(COOKIE)):
            return True, 200, ""
        return False, 401, "Sign in first."
    if s.groq_key_source == "server":
        return False, 503, "A server Groq key is set but no APP_PASSWORD or CONTENT_STUDIO_API_TOKEN. Set one so strangers cannot spend your key."
    return True, 200, ""


async def access(request: Request) -> None:
    """Auth check and per-request Groq key. Async on purpose: the key's context then reaches the sync endpoint."""
    ok, status, msg = _gate(request.headers, request.cookies)
    if not ok:
        raise HTTPException(status, msg)
    use_session_groq_key(request.headers.get("x-groq-key"))


_db_ok = False


def _db_problem() -> str:
    """Plain-language reason the database can't be used, or ''. A good result is remembered."""
    global _db_ok
    if _db_ok:
        return ""
    from content_studio import store

    problem = store.check_database() or ""
    _db_ok = not problem
    return problem


def app_version() -> str:
    return (os.environ.get("VERCEL_GIT_COMMIT_SHA") or "dev")[:7]


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Content Studio API", version="1.0", lifespan=lifespan,
              description="Assign Bangalore stories to the researcher, writer and editor agents, and decide on the results.")


# Only local host names by default, so a web page can't reach this API through DNS rebinding.
# Set CONTENT_STUDIO_ALLOWED_HOSTS (comma-separated) when you host it elsewhere, and set a token.
_hosts = [h.strip() for h in (os.environ.get("CONTENT_STUDIO_ALLOWED_HOSTS") or "localhost,127.0.0.1,testserver").split(",") if h.strip()]
# Vercel and Render give each deployment its own host name; allow this project's own.
_hosts += [h for h in (os.environ.get("RENDER_EXTERNAL_HOSTNAME"), os.environ.get("VERCEL_URL"), os.environ.get("VERCEL_BRANCH_URL"), os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")) if h]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_hosts)


@app.exception_handler(service.NotFound)
async def _not_found(_r, exc):
    return JSONResponse({"detail": f"Not found: {exc}"}, status_code=404)


@app.exception_handler(TransitionError)
async def _conflict(_r, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(ValueError)
async def _bad(_r, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.middleware("http")
async def _mcp_auth(request: Request, call_next):
    if request.url.path.startswith("/mcp"):
        s = get_settings()
        if not (s.api_token and _bearer_ok(request.headers.get("authorization"))) and (s.api_token or s.groq_key_source == "server"):
            return JSONResponse({"detail": "Missing or wrong bearer token."}, status_code=401)
    return await call_next(request)


class AssignIn(BaseModel):
    topic: str = Field(min_length=5, max_length=300)
    angle: str = ""
    domain: str = "civic"
    source_urls: list[str] = []


class NoteIn(BaseModel):
    note: str = ""


class ReworkIn(BaseModel):
    agent: str
    note: str


class KillIn(BaseModel):
    reason: str


class AckIn(BaseModel):
    index: int
    acknowledged: bool = True


class PickIn(BaseModel):
    pick: str


class LoginIn(BaseModel):
    password: str = ""


class RetireIn(BaseModel):
    retired: bool = True


class FileIn(BaseModel):
    content: str
    note: str = ""


auth = [Depends(access)]


@app.get("/health")
def health():
    s = get_settings()
    return {"ok": True, "mock": s.mock, "version": app_version()}


@app.get("/api/auth/status")
def auth_status(request: Request):
    s = get_settings()
    ok, status, _ = _gate(request.headers, request.cookies)
    return {"authed": ok, "password_required": bool(s.app_password), "blocked": status == 503,
            "mock": s.mock, "server_key": s.groq_key_source == "server", "version": app_version(),
            "domains": DOMAINS, "max_reworks": MAX_REWORKS, "db_problem": _db_problem()}


@app.post("/api/auth/login")
def login(body: LoginIn, response: Response):
    s = get_settings()
    if not s.app_password:
        return {"authed": True}
    if not hmac.compare_digest(body.password.encode(), s.app_password.encode()):
        raise HTTPException(401, "That password is not right.")
    response.set_cookie(COOKIE, make_cookie(), max_age=SESSION_SECONDS, httponly=True, samesite="lax",
                        secure=os.environ.get("VERCEL") is not None, path="/")
    return {"authed": True}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"authed": False}


# Long steps (the agents) run inside the request. The web app creates the story with wait=false,
# then calls /process and polls the story to show progress. Scripts leave wait on and get the result.

@app.post("/api/runs", dependencies=auth, status_code=201)
def assign(body: AssignIn, wait: bool = True):
    return service.assign_story(body.topic, body.angle, body.domain, body.source_urls, run_now=wait)


@app.post("/api/runs/{run_id}/process", dependencies=auth)
def process(run_id: str):
    return service.process(run_id)


@app.get("/api/runs", dependencies=auth)
def runs(state: str | None = None, limit: int = 50):
    return service.list_runs(state, limit)


@app.get("/api/runs/{run_id}", dependencies=auth)
def run(run_id: str):
    return service.get_run(run_id)


@app.post("/api/runs/{run_id}/acknowledge", dependencies=auth)
def acknowledge(run_id: str, body: AckIn):
    return service.acknowledge_flag(run_id, body.index, body.acknowledged)


@app.post("/api/runs/{run_id}/approve", dependencies=auth)
def approve(run_id: str, body: NoteIn):
    return service.approve(run_id, body.note)


@app.post("/api/runs/{run_id}/rework", dependencies=auth)
def rework(run_id: str, body: ReworkIn, wait: bool = True):
    return service.rework(run_id, body.agent, body.note, run_now=wait)


@app.post("/api/runs/{run_id}/retry", dependencies=auth)
def retry(run_id: str, wait: bool = True):
    return service.retry(run_id, run_now=wait)


@app.post("/api/runs/{run_id}/kill", dependencies=auth)
def kill(run_id: str, body: KillIn):
    return service.kill(run_id, body.reason)


@app.get("/api/failures", dependencies=auth)
def failures(status: str | None = None):
    return service.list_failures(status)


@app.post("/api/failures/{failure_id}/dismiss", dependencies=auth)
def dismiss(failure_id: str):
    service.dismiss_failure(failure_id)
    return {"ok": True}


@app.post("/api/failures/{failure_id}/improve", dependencies=auth)
def improve(failure_id: str):
    return service.run_improvement(failure_id)


@app.get("/api/proposals/{proposal_id}", dependencies=auth)
def proposal(proposal_id: str):
    return service.get_proposal(proposal_id)


@app.post("/api/proposals/{proposal_id}/pick", dependencies=auth)
def pick(proposal_id: str, body: PickIn):
    return service.record_pick(proposal_id, body.pick)


@app.post("/api/proposals/{proposal_id}/adopt", dependencies=auth)
def adopt(proposal_id: str):
    return service.adopt_proposal(proposal_id)


@app.post("/api/proposals/{proposal_id}/reject", dependencies=auth)
def reject(proposal_id: str):
    return service.reject_proposal(proposal_id)


@app.get("/api/harness", dependencies=auth)
def harness():
    return {"version": service.harness_version(), "files": service.harness_files()}


@app.put("/api/harness/{path:path}", dependencies=auth)
def save_file(path: str, body: FileIn):
    try:
        service.save_harness_file(path, body.content, body.note)
    except InvalidEdit as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"version": service.harness_version()}


@app.post("/api/harness-revert/{path:path}", dependencies=auth)
def revert_file(path: str):
    service.revert_harness_file(path)
    return {"version": service.harness_version()}


@app.get("/api/lessons", dependencies=auth)
def lessons():
    return service.list_lessons()


@app.post("/api/lessons/{lesson_id}/retire", dependencies=auth)
def retire(lesson_id: str, body: RetireIn):
    service.set_lesson_retired(lesson_id, body.retired)
    return {"ok": True}


@app.post("/api/evals", dependencies=auth)
def evals():
    return service.run_evals()


@app.get("/api/evals/latest", dependencies=auth)
def latest_evals():
    return service.latest_eval()


@app.get("/api/overview", dependencies=auth)
def overview(days: int = 7):
    return service.overview(days)


# Host names are already checked by TrustedHostMiddleware above, so the MCP layer's own list is off.
app.mount("/mcp", mcp.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True,
                                          transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)))


# The web app, exported by `STATIC_EXPORT=1 npm run build` into out/ (the Docker image does this).
# Mounted last so /api, /mcp and /health win. On Vercel there is no out/ folder and Next.js serves the pages.
_WEB = Path(__file__).resolve().parents[1] / "out"
if _WEB.is_dir():
    from starlette.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_WEB, html=True), name="web")
