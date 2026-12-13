"""Tracing: one trace per story, one span per agent.

Spans are always saved in our own store (the Control room reads them there).
When OPIK_API_KEY is set they are also sent to Opik's REST API (plain httpx,
no SDK, so the deploy bundle stays small), along with the editor's decisions
as feedback scores. Tracing failures never stop a story.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import httpx

from .config import get_settings

log = logging.getLogger(__name__)

BASE_URL = "https://www.comet.com/opik/api/"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uuid7() -> str:
    """Opik wants time-ordered ids (UUID v7)."""
    import os
    import time

    ms = int(time.time() * 1000)
    b = bytearray(ms.to_bytes(6, "big") + os.urandom(10))
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def _post(method: str, path: str, payload: dict) -> None:
    s = get_settings()
    if not s.opik_api_key:
        return
    headers = {"Authorization": s.opik_api_key, "Content-Type": "application/json"}
    if s.opik_workspace:
        headers["Comet-Workspace"] = s.opik_workspace
    try:
        r = httpx.request(method, BASE_URL + path, json=payload, headers=headers, timeout=8)
        if r.status_code >= 300:
            log.warning("Opik %s returned %s", path, r.status_code)
    except Exception as exc:  # pragma: no cover - depends on Opik being reachable
        log.warning("Opik %s failed: %s", path, exc)


def enabled() -> bool:
    return bool(get_settings().opik_api_key)


class Trace:
    def __init__(self, name: str, run_id: str, inputs: dict, metadata: dict):
        self.run_id = run_id
        self.id = _uuid7() if enabled() else ""
        self._name, self._inputs = name, inputs
        self._meta = {"run_id": run_id, **metadata}
        self._start = _now()
        self._spans: list[dict] = []

    def span(self, agent: str, model: str, inputs: dict, outputs: dict, tokens_in: int, tokens_out: int, guardrails: list[dict]):
        if not self.id:
            return
        self._spans.append({
            "id": _uuid7(), "trace_id": self.id, "project_name": get_settings().opik_project,
            "name": agent, "type": "llm", "model": model, "start_time": _now(), "end_time": _now(),
            "input": inputs, "output": outputs,
            "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out, "total_tokens": tokens_in + tokens_out},
            "metadata": {"guardrails": guardrails},
        })

    def end(self, outputs: dict):
        if not self.id:
            return
        project = get_settings().opik_project
        _post("POST", "v1/private/traces/batch", {"traces": [{
            "id": self.id, "project_name": project, "name": self._name, "start_time": self._start,
            "end_time": _now(), "input": self._inputs, "output": outputs, "metadata": self._meta}]})
        if self._spans:
            _post("POST", "v1/private/spans/batch", {"spans": self._spans})


DECISION_SCORE = {"approve": 1.0, "rework": 0.5, "kill": 0.0}


def log_decision(trace_id: str, decision: str, reason: str) -> None:
    if not (enabled() and trace_id):
        return
    _post("PUT", "v1/private/traces/feedback-scores", {"scores": [{
        "id": trace_id, "project_name": get_settings().opik_project, "name": "editor_decision",
        "value": DECISION_SCORE[decision], "reason": reason[:500], "source": "sdk"}]})
