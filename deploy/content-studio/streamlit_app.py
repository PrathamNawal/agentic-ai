"""Streamlit Community Cloud entry point for Content Studio.

Streamlit Cloud installs requirements with an unquoted path, which breaks on the
space in "Multi Agents". This launcher lives at a path with no spaces, next to
its own requirements.txt, and runs the real app from its folder.
"""

import runpy
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "Multi Agents" / "content-studio-agent"
sys.path.insert(0, str(APP_DIR))
runpy.run_path(str(APP_DIR / "streamlit_app.py"), run_name="__main__")
