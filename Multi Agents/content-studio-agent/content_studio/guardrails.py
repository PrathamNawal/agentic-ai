"""Code checks that run on every step. Results are saved with the run and sent to tracing."""

from __future__ import annotations

import re

from .schemas import Claim, Draft, ResearchBrief, Source

# Defence in depth only. The real protections are: sources are passed to the
# model as marked, untrusted data; every quote is checked against its page; and
# code adds high flags for anything unsourced, which the human must acknowledge.
INJECTION_PATTERNS = [
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)*(previous|prior|above|earlier|preceding|system)\s+(instructions|prompts?|rules|messages)",
    r"you are (now )?(an? )?(ai|assistant|language model|llm|chatbot)\b",
    r"(reveal|print|show|repeat) (your|the) (system )?(prompt|instructions)",
    r"\bas an ai\b",
    r"new instructions\s*:",
    r"do not tell the (user|editor|human)",
    r"</?(system|assistant|instructions?)>",
]


def result(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s'%.,₹-]", " ", s)).strip()


def words(s: str) -> int:
    return len(re.findall(r"\b[\w'’₹,.-]+\b", s))


def injection_check(text: str) -> str | None:
    low = text.lower()
    for pat in INJECTION_PATTERNS:
        m = re.search(pat, low)
        if m:
            return m.group(0)
    return None


def check_sources(sources: list[Source]) -> tuple[list[Source], list[dict]]:
    """Drop pages that carry instructions aimed at a model."""
    kept, out = [], []
    for s in sources:
        hit = injection_check(s.title + "\n" + s.fetched_text)
        if hit:
            out.append(result("Injection check", "blocked", f"Dropped '{s.title}': it contains \"{hit}\"."))
        else:
            kept.append(s)
    if not any(r["status"] == "blocked" for r in out):
        out.append(result("Injection check", "pass", f"{len(kept)} pages checked, none dropped."))
    return kept, out


def claim_supported(claim: Claim, sources: dict[str, Source]) -> bool:
    if not claim.source_ids or not claim.quote.strip():
        return False
    q = norm(claim.quote)
    return any(sid in sources and q and q in norm(sources[sid].fetched_text) for sid in claim.source_ids)


def check_brief(brief: ResearchBrief, sources: list[Source], max_claims: int) -> list[dict]:
    by_id = {s.id: s for s in sources}
    out = []
    unsupported = [c.id for c in brief.claims if not claim_supported(c, by_id)]
    n = len(brief.claims)
    if n == 0:
        out.append(result("Source on every claim", "fail", "The brief has no claims."))
    elif unsupported:
        out.append(result("Source on every claim", "warn", f"{n - len(unsupported)} of {n} claims have a quote found in their source. Unsupported: {', '.join(unsupported)}."))
    else:
        out.append(result("Source on every claim", "pass", f"All {n} claims have a quote found in their source."))
    if n > max_claims:
        out.append(result("Claim limit", "warn", f"{n} claims, over the limit of {max_claims}."))
    return out


def unsupported_claim_ids(brief: ResearchBrief, sources: list[Source]) -> set[str]:
    by_id = {s.id: s for s in sources}
    return {c.id for c in brief.claims if not claim_supported(c, by_id)}


def has_fact(text: str) -> bool:
    """A paragraph with a number or a quotation states a fact that needs a source."""
    return bool(re.search(r"\d|\"|“|\bsaid\b", text))


def layout_check(d: Draft, limits: dict) -> list[dict]:
    out = []
    hw = words(d.headline)
    iw = words(d.intro.text)
    bw = sum(words(p.text) for p in d.body)
    total = hw + iw + bw + words(d.closing.text)
    problems = []
    if not d.headline.strip():
        problems.append("no headline")
    if not d.dateline.upper().startswith("BENGALURU"):
        problems.append("dateline does not start with BENGALURU")
    if hw > limits["headline_max_words"]:
        problems.append(f"headline {hw} words (max {limits['headline_max_words']})")
    if iw > limits["intro_max_words"]:
        problems.append(f"intro {iw} words (max {limits['intro_max_words']})")
    if bw < limits["body_min_words"]:
        problems.append(f"body {bw} words (min {limits['body_min_words']})")
    if not (limits["total_min_words"] <= total <= limits["total_max_words"]):
        problems.append(f"total {total} words ({limits['total_min_words']}–{limits['total_max_words']})")
    if not d.closing.text.strip():
        problems.append("no closing line")
    if problems:
        out.append(result("Layout and word limits", "fail", "; ".join(problems) + "."))
    else:
        out.append(result("Layout and word limits", "pass", f"Headline {hw}, intro {iw}, total {total} words."))
    return out


def draft_claims_check(d: Draft, brief: ResearchBrief) -> list[dict]:
    known = {c.id for c in brief.claims}
    used = {cid for p in [d.intro, *d.body, d.closing] for cid in p.claim_ids}
    unknown = sorted(used - known)
    if unknown:
        return [result("Only facts from the brief", "fail", f"The draft cites claims that are not in the brief: {', '.join(unknown)}.")]
    return [result("Only facts from the brief", "pass", f"The draft uses {len(used)} of {len(known)} claims.")]


def layout_stats(d: Draft) -> dict:
    return {
        "headline": words(d.headline),
        "intro": words(d.intro.text),
        "total": words(d.headline) + words(d.intro.text) + sum(words(p.text) for p in d.body) + words(d.closing.text),
    }
