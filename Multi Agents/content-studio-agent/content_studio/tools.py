"""The Researcher's tools: web search and page fetch.

Retrieval is plain code, not a model decision, so every source the brief cites
is a page we actually fetched and can check the quotes against.
"""

from __future__ import annotations

import html
import re

import httpx

from .config import MAX_PAGES
from .schemas import Assignment, Source

USER_AGENT = "ContentStudio/0.1 (newsroom research bot)"
PAGE_CHARS = 6000

BLOCKED_HOSTS = ("facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com")


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header|form)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>|</p>|</h\d>|</li>", "\n", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    text = html.unescape(raw)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def title_of(raw: str, fallback: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw)
    return html.unescape(m.group(1)).strip()[:200] if m else fallback


def fetch(url: str, timeout: float = 12.0) -> tuple[str, str]:
    r = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype and "text" not in ctype:
        raise ValueError(f"Not a text page: {ctype}")
    return title_of(r.text, url), html_to_text(r.text)[:PAGE_CHARS]


def search(query: str, max_results: int = 8) -> list[dict]:
    from ddgs import DDGS

    with DDGS() as d:
        return list(d.text(query, region="in-en", max_results=max_results))


def gather_sources(a: Assignment) -> tuple[list[Source], list[str]]:
    """Editor's links first, then search results. Returns sources and notes on what failed."""
    urls: list[tuple[str, str]] = [(u, "") for u in a.source_urls if u.strip()]
    notes: list[str] = []
    try:
        for hit in search(f"{a.topic} Bengaluru"):
            url = hit.get("href") or hit.get("url") or ""
            if url and not any(h in url for h in BLOCKED_HOSTS):
                urls.append((url, hit.get("title", "")))
    except Exception as exc:  # search outages should not stop the editor's own links
        notes.append(f"Search failed: {exc}")
    sources: list[Source] = []
    seen: set[str] = set()
    for url, title in urls:
        if len(sources) >= MAX_PAGES or url in seen:
            continue
        seen.add(url)
        try:
            page_title, text = fetch(url)
        except Exception as exc:
            notes.append(f"Could not fetch {url}: {exc}")
            continue
        if len(text) < 200:
            continue
        publisher = re.sub(r"^www\.", "", httpx.URL(url).host or "")
        sources.append(Source(id=f"s{len(sources) + 1}", url=url, title=title or page_title, publisher=publisher, fetched_text=text))
    return sources, notes
