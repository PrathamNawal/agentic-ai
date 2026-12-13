"""The Researcher's tools: web search and page fetch.

Retrieval is plain code, not a model decision, so every source the brief cites
is a page we actually fetched and can check the quotes against.
"""

from __future__ import annotations

import html
import ipaddress
import re
import socket
from urllib.parse import urlsplit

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


MAX_BYTES = 2_000_000
MAX_REDIRECTS = 5


def check_url(url: str) -> None:
    """Refuse anything but public http(s) hosts, so a source link can't reach internal services."""
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"Only http and https links can be fetched: {url[:100]}")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"Can't resolve {u.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError(f"{u.hostname} is not a public address.")


def fetch(url: str, timeout: float = 12.0) -> tuple[str, str]:
    """Fetch a page: public hosts only, every redirect re-checked, at most 2 MB read."""
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=timeout, follow_redirects=False) as c:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url)
            with c.stream("GET", url) as r:
                if r.is_redirect:
                    url = str(r.url.join(r.headers.get("location", "")))
                    continue
                r.raise_for_status()
                ctype = r.headers.get("content-type", "")
                if "html" not in ctype and "text" not in ctype:
                    raise ValueError(f"Not a text page: {ctype}")
                body = bytearray()
                for chunk in r.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        break
                raw = body[:MAX_BYTES].decode(r.encoding or "utf-8", errors="replace")
                return title_of(raw, url), html_to_text(raw)[:PAGE_CHARS]
    raise ValueError("Too many redirects.")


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
