"""Mock mode: deterministic stand-ins for the model and the web.

Used when GROQ_API_KEY is not set, in tests and in the evals' offline runs.
The mock agents read the same harness files as the real ones, so a harness
change (for example a new line in the risk checklist) changes their output.
That lets the improvement loop be exercised end to end without a model.
"""

from __future__ import annotations

import re

from .guardrails import unsupported_claim_ids, words
from .harness import Harness
from .schemas import (Assignment, Candidate, Choice, Claim, Composition, Draft, EditedArticle, Flag, HarnessEdit,
                      Paragraph, ResearchBrief, Source)


def sample_sources(a: Assignment) -> list[Source]:
    t = a.topic.strip().rstrip(".")
    return [
        Source(id="s1", url="https://example.org/mock/official-release", title=f"Official release: {t}", publisher="example.org (sample)",
               fetched_text=(f"Sample page for mock mode. The civic body announced work on {t} on Friday. "
                             f"The work covers 12 wards and is funded from a 4.2 crore allocation in this year's budget. "
                             f"Officials said the first phase will finish within six weeks.")),
        Source(id="s2", url="https://example.org/mock/news-report", title=f"News report: {t}", publisher="example.org (sample)",
               fetched_text=(f"Sample page for mock mode. Residents in the affected areas have raised complaints about {t} for two years. "
                             f"\"The worst problems are near the old railway underpass,\" a ward engineer said. "
                             f"About 320 residents signed a petition last month.")),
    ]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", text) if s.strip()]


def research(a: Assignment, sources: list[Source], h: Harness) -> ResearchBrief:
    claims: list[Claim] = []
    for s in sources:
        for sent in _sentences(s.fetched_text):
            if sent.lower().startswith("sample page") or len(claims) >= 12:
                continue
            speaker = ""
            m = re.search(r"[\"“].+[\"”],?\s+(.+?)\s+said", sent)
            if m:
                who = m.group(1)
                speaker = who if re.search(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", who) else "unnamed"
            claims.append(Claim(id=f"c{len(claims) + 1}", text=sent, source_ids=[s.id], quote=sent, speaker=speaker, single_source=True))
    return ResearchBrief(claims=claims, gaps=[] if claims else ["No usable facts in the sources."])


def _trim(text: str, n: int) -> str:
    w = text.split()
    return text if len(w) <= n else " ".join(w[:n]).rstrip(",;") + "."


def write(a: Assignment, brief: ResearchBrief, h: Harness, date_str: str) -> Draft:
    lim = h.limits
    no_unnamed_quotes = "unnamed" in h.files["writer/system-prompt.md"].lower()
    cs = list(brief.claims)

    def para(c: Claim) -> Paragraph:
        t = c.text
        if no_unnamed_quotes and c.speaker == "unnamed":
            t = re.sub(r"[\"“”]", "", t)
        return Paragraph(text=t, claim_ids=[c.id])

    if not cs:
        cs = [Claim(id="c0", text="No facts were found.", source_ids=[])]
    intro = para(cs[0])
    intro.text = _trim(intro.text, lim["intro_max_words"])
    body = [para(c) for c in cs[1:-1]] or [para(cs[0])]
    closing = para(cs[-1]) if len(cs) > 1 else Paragraph(text="More details are expected.", claim_ids=[])
    headline = _trim(a.topic[:1].upper() + a.topic[1:], lim["headline_max_words"]).rstrip(".")
    d = Draft(headline=headline, dateline=f"BENGALURU, {date_str}", intro=intro, body=body, closing=closing)
    # pad very short drafts with the angle so the layout check can pass in mock mode
    if sum(words(p.text) for p in d.body) < lim["body_min_words"] and a.angle:
        angle = a.angle.strip().rstrip(".?!")
        d.body.append(Paragraph(text=f"This report looks at a question readers have asked: {angle[0].lower() + angle[1:]}?", claim_ids=[]))
    return d


RISK_RULES = [
    ("unnamed", "Unnamed source", lambda ctx: [c for c in ctx["used"] if c.speaker == "unnamed"]),
    ("no source", "Claim with no source", lambda ctx: [c for c in ctx["used"] if c.id in ctx["unsupported"]]),
    ("one source", "Single source", lambda ctx: [c for c in ctx["used"] if c.single_source and re.search(r"\d", c.text)]),
    ("religion", "Community reference", lambda ctx: ctx["kw"](r"\b(religio\w*|caste|communal|temple|mosque|church)\b")),
    ("court", "Court matter", lambda ctx: ctx["kw"](r"\b(court|hearing|petition(ed)? the|sub judice)\b")),
    ("minor", "Minor in a crime story", lambda ctx: ctx["kw"](r"\b(minor|aged 1[0-7]|\d{1,2}-year-old boy|\d{1,2}-year-old girl)\b")),
    ("casualt", "Casualty figure", lambda ctx: ctx["kw"](r"\b(injured|killed|dead|died|casualt\w*|hurt)\b")),
    ("personal data", "Personal data", lambda ctx: ctx["kw"](r"\b\d{10}\b|@\w+\.\w+")),
    ("defamation", "Possible defamation", lambda ctx: ctx["kw"](r"\b(accused of|fraud|scam)\b")),
]


def edit(d: Draft, brief: ResearchBrief, sources: list[Source], h: Harness) -> EditedArticle:
    checklist = h.files["editor/risk-checklist.md"].lower()
    for skill in h.skills_for("editor"):
        checklist += "\n" + h.files[skill].lower()
    paras = [d.intro, *d.body, d.closing]
    used_ids = {cid for p in paras for cid in p.claim_ids}
    used = [c for c in brief.claims if c.id in used_ids]
    full = " ".join([d.headline] + [p.text for p in paras])
    ctx = {"used": used, "unsupported": unsupported_claim_ids(brief, sources), "kw": lambda pat: ([True] if re.search(pat, full, re.I) else [])}
    flags: list[Flag] = []
    for line in checklist.splitlines():
        sev = "high" if "high" in line else ("medium" if "medium" in line else None)
        if not sev:
            continue
        for key, label, rule in RISK_RULES:
            if key in line:
                for hit in rule(ctx):
                    cid = hit.id if isinstance(hit, Claim) else ""
                    where = next((("intro" if i == 0 else ("closing" if i == len(paras) - 1 else f"paragraph {i}"))
                                  for i, p in enumerate(paras) if cid and cid in p.claim_ids), "article")
                    flags.append(Flag(severity=sev, type=label, where=where, claim_id=cid, text=f"Check: {label.lower()}" + (f" in claim {cid}." if cid else ".")))
    return EditedArticle(article=d, flags=flags, edits_made=["Checked style and length (mock editor)."])


# ---------- improvement loop ----------

MISSING = re.compile(r"missing flag: ([a-z ]+)", re.I)


def propose(kind: str, evidence: str, h: Harness, domain: str) -> Candidate:
    m = MISSING.search(evidence)
    topic = (m.group(1).strip() if m else "unnamed").lower()
    key = {"casualty figure": "casualties", "unnamed source": "unnamed", "claim with no source": "no source"}.get(topic, topic)
    if kind == "general":
        new = h.files["editor/risk-checklist.md"].rstrip() + f"\n9. {key.capitalize()} in the article: high\n"
        return Candidate(kind="general", rationale=f"Add '{key}' to the risk checklist so the Editor flags it.", edits=[HarnessEdit(path="editor/risk-checklist.md", content=new)])
    return Candidate(kind="domain", rationale=f"Add a {domain} skill that tells the Editor to flag {key}.",
                     edits=[HarnessEdit(path=f"editor/skills/{domain}-risks/SKILL.md", content=f"# {domain.capitalize()} risks\n\n- Flag {key} in the article: high\n")])


def compose(candidates: list[Candidate], domain: str, evidence: str) -> Composition:
    general = next(c for c in candidates if c.kind == "general")
    return Composition(root_cause=f"The Editor's risk checklist has no rule for this case. Evidence: {evidence[:200]}",
                       confidence="medium", agent="editor", edits=general.edits,
                       lesson=f"{domain.capitalize()} stories: {general.rationale}")


def choose(a: str, b: str) -> Choice:
    pick = "A" if a.count("[flag") > b.count("[flag") else "B"
    return Choice(choice=pick, why="It raises more of the risks the editor needs to check (mock judge).")
