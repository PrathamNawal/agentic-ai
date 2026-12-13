"""Tracing: one trace per story, one span per agent.

Spans are always saved in our own store (the Control room reads them there).
When OPIK_API_KEY is set they are also sent to Opik, along with the editor's
decisions as feedback scores. Tracing failures never stop a story.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from .config import get_settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client():
    s = get_settings()
    if not s.opik_api_key:
        return None
    try:
        import opik

        opik.configure(api_key=s.opik_api_key, workspace=s.opik_workspace, use_local=False, force=True, automatic_approvals=True)
        return opik.Opik(project_name=s.opik_project)
    except Exception as exc:  # pragma: no cover - depends on Opik being reachable
        log.warning("Opik is not available: %s", exc)
        return None


def enabled() -> bool:
    return _client() is not None


class Trace:
    def __init__(self, name: str, run_id: str, inputs: dict, metadata: dict):
        self.run_id = run_id
        self.id = ""
        self._t = None
        c = _client()
        if c:
            try:
                self._t = c.trace(name=name, input=inputs, metadata={"run_id": run_id, **metadata})
                self.id = self._t.id
            except Exception as exc:  # pragma: no cover
                log.warning("Opik trace failed: %s", exc)

    def span(self, agent: str, model: str, inputs: dict, outputs: dict, tokens_in: int, tokens_out: int, guardrails: list[dict]):
        if not self._t:
            return
        try:
            self._t.span(name=agent, type="llm", model=model, input=inputs, output=outputs,
                         usage={"prompt_tokens": tokens_in, "completion_tokens": tokens_out, "total_tokens": tokens_in + tokens_out},
                         metadata={"guardrails": guardrails})
        except Exception as exc:  # pragma: no cover
            log.warning("Opik span failed: %s", exc)

    def end(self, outputs: dict):
        if not self._t:
            return
        try:
            self._t.end(output=outputs)
            _client().flush()
        except Exception as exc:  # pragma: no cover
            log.warning("Opik end failed: %s", exc)


DECISION_SCORE = {"approve": 1.0, "rework": 0.5, "kill": 0.0}


def log_decision(trace_id: str, decision: str, reason: str) -> None:
    c = _client()
    if not (c and trace_id):
        return
    try:
        c.log_traces_feedback_scores([{"id": trace_id, "name": "editor_decision", "value": DECISION_SCORE[decision], "reason": reason[:500]}])
    except Exception as exc:  # pragma: no cover
        log.warning("Opik feedback failed: %s", exc)
