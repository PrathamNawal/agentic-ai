import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Every test gets demo mode and its own SQLite file."""
    for k in ("GROQ_API_KEY", "OPIK_API_KEY", "GITHUB_TOKEN", "CONTENT_STUDIO_API_TOKEN", "APP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CONTENT_STUDIO_MOCK", "1")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    from content_studio import config

    config.get_settings.cache_clear() if hasattr(config.get_settings, "cache_clear") else None
    yield
    config.get_settings.cache_clear() if hasattr(config.get_settings, "cache_clear") else None
