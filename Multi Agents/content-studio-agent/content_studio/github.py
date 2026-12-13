"""Optional: open a pull request with an adopted harness change.

Used only when GITHUB_TOKEN and GITHUB_REPO are set. Without them, an adopted
change is stored in the database and shown in the Harness tab, and the owner
copies it into the repo by hand.
"""

from __future__ import annotations

import base64

import httpx

from .config import get_settings

HARNESS_REPO_DIR = "Multi Agents/content-studio-agent/harness"
API = "https://api.github.com"


def enabled() -> bool:
    s = get_settings()
    return bool(s.github_token and s.github_repo)


def open_pull_request(branch: str, title: str, body: str, files: dict[str, str]) -> str:
    s = get_settings()
    h = {"Authorization": f"Bearer {s.github_token}", "Accept": "application/vnd.github+json"}
    repo = s.github_repo
    with httpx.Client(base_url=API, headers=h, timeout=20) as c:
        base_sha = c.get(f"/repos/{repo}/git/ref/heads/{s.github_base_branch}").raise_for_status().json()["object"]["sha"]
        c.post(f"/repos/{repo}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": base_sha}).raise_for_status()
        for path, content in files.items():
            full = f"{HARNESS_REPO_DIR}/{path}"
            existing = c.get(f"/repos/{repo}/contents/{full}", params={"ref": branch})
            payload = {"message": f"Update harness: {path}", "branch": branch, "content": base64.b64encode(content.encode()).decode()}
            if existing.status_code == 200:
                payload["sha"] = existing.json()["sha"]
            c.put(f"/repos/{repo}/contents/{full}", json=payload).raise_for_status()
        pr = c.post(f"/repos/{repo}/pulls", json={"title": title, "head": branch, "base": s.github_base_branch, "body": body, "draft": True}).raise_for_status().json()
        return pr["html_url"]
