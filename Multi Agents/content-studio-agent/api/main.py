"""REST API and MCP server for Content Studio, in one FastAPI app.

    uvicorn api.main:app --port 8000        (run from the content-studio-agent folder)

REST lives under /api, the MCP server (streamable HTTP) at /mcp, and both call
content_studio.service, the same core API the Streamlit app uses. Set
CONTENT_STUDIO_API_TOKEN to require "Authorization: Bearer <token>" on both.
For an MCP client that only speaks stdio, run `python -m api.mcp_stdio`.
"""

from __future__ import annotations

import contextlib
import hmac
import os
import sys
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from content_studio import service  # noqa: E402
from content_studio.config import get_settings  # noqa: E402
from content_studio.harness import InvalidEdit  # noqa: E402
from content_studio.state import TransitionError  # noqa: E402

from .mcp_server import mcp  # noqa: E402


def _token_ok(header: str | None) -> bool:
    token = get_settings().api_token
    if not token:
        return True
    return bool(header) and hmac.compare_digest(header.encode(), f"Bearer {token}".encode())


def require_token(request: Request) -> None:
    if not _token_ok(request.headers.get("authorization")):
        raise HTTPException(401, "Missing or wrong bearer token.")


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Content Studio API", version="1.0", lifespan=lifespan,
              description="Assign Bangalore stories to the researcher, writer and editor agents, and decide on the results.")


# Only local host names by default, so a web page can't reach this API through DNS rebinding.
# Set CONTENT_STUDIO_ALLOWED_HOSTS (comma-separated) when you host it elsewhere, and set a token.
_hosts = [h.strip() for h in (os.environ.get("CONTENT_STUDIO_ALLOWED_HOSTS") or "localhost,127.0.0.1").split(",") if h.strip()]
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
    if request.url.path.startswith("/mcp") and not _token_ok(request.headers.get("authorization")):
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


class FileIn(BaseModel):
    content: str
    note: str = ""


auth = [Depends(require_token)]


@app.get("/health")
def health():
    s = get_settings()
    return {"ok": True, "mock": s.mock, "harness_version": service.harness_version()}


@app.post("/api/runs", dependencies=auth, status_code=202)
def assign(body: AssignIn, tasks: BackgroundTasks):
    run = service.assign_story(body.topic, body.angle, body.domain, body.source_urls, run_now=False)
    tasks.add_task(service.process, run["id"])
    return run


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


@app.post("/api/runs/{run_id}/rework", dependencies=auth, status_code=202)
def rework(run_id: str, body: ReworkIn, tasks: BackgroundTasks):
    r = service.rework(run_id, body.agent, body.note, run_now=False)
    tasks.add_task(service.process, run_id)
    return r


@app.post("/api/runs/{run_id}/retry", dependencies=auth, status_code=202)
def retry(run_id: str, tasks: BackgroundTasks):
    r = service.retry(run_id, run_now=False)
    tasks.add_task(service.process, run_id)
    return r


@app.post("/api/runs/{run_id}/kill", dependencies=auth)
def kill(run_id: str, body: KillIn):
    return service.kill(run_id, body.reason)


@app.get("/api/failures", dependencies=auth)
def failures(status: str | None = None):
    return service.list_failures(status)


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


@app.get("/api/lessons", dependencies=auth)
def lessons():
    return service.list_lessons()


@app.post("/api/evals", dependencies=auth)
def evals():
    return service.run_evals()


@app.get("/api/overview", dependencies=auth)
def overview(days: int = 7):
    return service.overview(days)


app.mount("/mcp", mcp.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True))
