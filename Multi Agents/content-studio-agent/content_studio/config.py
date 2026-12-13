"""Settings, read from environment variables or Streamlit secrets.

Nothing here is secret by default. Keys are read at call time so the app can
start without them and run in mock mode.
"""

from __future__ import annotations

import os
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
HARNESS_DIR = PROJECT_DIR / "harness"

DOMAINS = ["civic", "transport", "weather", "crime", "events"]
AGENTS = ["researcher", "writer", "editor"]

# Groq prices in USD per million tokens (input, output). Estimates used only
# for the cost figures shown in the app. Check Groq's pricing page and update.
PRICES = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "openai/gpt-oss-120b": (0.15, 0.75),
    "mock": (0.0, 0.0),
}
# A model missing from PRICES is charged at this rate, so the budgets still hold.
FALLBACK_PRICE = (1.00, 3.00)

# Per-story limits enforced by the guardrails.
MAX_PAGES = 6
MAX_CLAIMS = 20
MAX_STEPS = 12
MAX_COST_PER_STORY_USD = 0.50
MAX_COST_PER_ROUND_USD = 3.00
# Improver calls per round: two candidates and a compose, each retried once at most, plus the blind pick.
MAX_IMPROVER_CALLS = 7
# Total spend allowed on one story across all its reworks.
MAX_COST_PER_RUN_USD = 1.50


def _secret(name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    try:  # Streamlit Community Cloud keeps secrets in st.secrets
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return None


# A Groq key the person typed into the web app. It lives only for their browser
# session (set again on every Streamlit rerun), and is never stored or logged.
_session_groq_key: ContextVar[str | None] = ContextVar("session_groq_key", default=None)


def use_session_groq_key(key: str | None) -> None:
    _session_groq_key.set((key or "").strip() or None)


@dataclass(frozen=True)
class Settings:
    groq_api_key: str | None
    groq_key_source: str  # "server" (env or secrets), "session" (typed in the app) or "" (none: demo mode)
    agent_model: str
    improver_model: str
    database_url: str
    mock: bool
    opik_api_key: str | None
    opik_workspace: str | None
    opik_project: str
    api_token: str | None
    app_password: str | None
    github_token: str | None
    github_repo: str | None
    github_base_branch: str


def get_settings() -> Settings:
    server_key = _secret("GROQ_API_KEY")
    groq = server_key or _session_groq_key.get()
    source = "server" if server_key else ("session" if groq else "")
    mock_flag = (_secret("CONTENT_STUDIO_MOCK") or "").lower() in ("1", "true", "yes")
    return Settings(
        groq_api_key=groq,
        groq_key_source=source,
        agent_model=_secret("AGENT_MODEL") or "llama-3.3-70b-versatile",
        improver_model=_secret("IMPROVER_MODEL") or "openai/gpt-oss-120b",
        database_url=_secret("DATABASE_URL") or f"sqlite:///{PROJECT_DIR / 'content_studio.db'}",
        mock=mock_flag or not groq,
        opik_api_key=_secret("OPIK_API_KEY"),
        opik_workspace=_secret("OPIK_WORKSPACE"),
        opik_project=_secret("OPIK_PROJECT_NAME") or "content-studio",
        api_token=_secret("CONTENT_STUDIO_API_TOKEN"),
        app_password=_secret("APP_PASSWORD"),
        github_token=_secret("GITHUB_TOKEN"),
        github_repo=_secret("GITHUB_REPO"),
        github_base_branch=_secret("GITHUB_BASE_BRANCH") or "main",
    )
