"""Vercel entry point: the whole FastAPI app (REST under /api, MCP at /mcp) is one Python function.

vercel.json rewrites /api/*, /mcp and /health here. Keep this the only file in api/:
Vercel turns every .py file in this folder into its own function.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.main import app  # noqa: E402,F401
