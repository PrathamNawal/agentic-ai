"""Runs the pipeline: Researcher, then Writer, then Editor.

`pipeline` is pure: it takes a harness snapshot and returns everything it
produced. The service saves the result; the evals and the improvement loop call
it directly with candidate harnesses.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from . import guardrails as G
from . import mock
from .agents import run_editor, run_researcher, run_writer
from .config import MAX_CLAIMS, MAX_COST_PER_STORY_USD, get_settings
from .harness import Harness
from .llm import LLM
from .schemas import Assignment, Draft, EditedArticle, ResearchBrief, Source


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class PipelineResult:
    sources: list[Source] = field(default_factory=list)
    brief: ResearchBrief | None = None
    draft: Draft | None = None
    edited: EditedArticle | None = None
    guardrails: list[dict] = field(default_factory=list)
    spans: list[dict] = field(default_factory=list)
    cost_usd: float = 0.0
    seconds: float = 0.0
    error: str = ""


def today_dateline() -> str:
    d = datetime.now()
    return f"{d.day} {d.strftime('%B')}"


def pipeline(a: Assignment, h: Harness, llm: LLM, *, sources: list[Source] | None = None, start: str = "researcher",
             brief: ResearchBrief | None = None, draft: Draft | None = None, notes: str = "",
             date_str: str | None = None, on_span=None) -> PipelineResult:
    """Run from `start` to the end. Earlier outputs are passed in when a rework starts later in the line."""
    res = PipelineResult(brief=brief, draft=draft)
    date_str = date_str or today_dateline()
    t_start = time.time()

    def record(agent: str, usage, files: list[str], summary: str, checks: list[dict], inputs: dict, outputs: dict):
        span = {"agent": agent, "model": usage.model, "seconds": round(usage.seconds, 2), "tokens_in": usage.tokens_in,
                "tokens_out": usage.tokens_out, "cost_usd": round(usage.cost_usd, 5), "harness_files": files,
                "summary": summary, "guardrails": checks}
        res.spans.append(span)
        res.guardrails.extend([{**c, "agent": agent} for c in checks])
        res.cost_usd += usage.cost_usd
        if on_span:
            on_span(span, inputs, outputs)
        if res.cost_usd > MAX_COST_PER_STORY_USD:
            raise BudgetExceeded(f"Story cost ${res.cost_usd:.2f}, over the ${MAX_COST_PER_STORY_USD:.2f} limit.")

    try:
        # Research
        if sources is None:
            if get_settings().mock:
                sources = mock.sample_sources(a)
                fetch_notes: list[str] = []
            else:
                from .tools import gather_sources

                sources, fetch_notes = gather_sources(a)
        else:
            fetch_notes = []
        sources, inj = G.check_sources(sources)
        res.sources = sources
        if start == "researcher" or res.brief is None:
            if not sources:
                raise RuntimeError("No usable source pages were found. " + " ".join(fetch_notes)
                                   + " Paste one or two links to news articles in the Source links box when you assign the story, and the agents will use those.")
            b, u = run_researcher(llm, h, a, sources, notes)
            if not b.claims:
                raise RuntimeError("The researcher found no facts in the sources.")
            checks = inj + G.check_brief(b, sources, MAX_CLAIMS)
            b.claims = b.claims[:MAX_CLAIMS]
            record("researcher", u, h.files_for("researcher"), f"{len(b.claims)} claims from {len(sources)} sources. {len(fetch_notes)} fetch problems.",
                   checks, {"topic": a.topic, "angle": a.angle, "sources": [s.url for s in sources]}, b.model_dump())
            res.brief = b
            notes_for_next = ""
        else:
            notes_for_next = notes
        unsupported = G.unsupported_claim_ids(res.brief, sources)

        # Write
        if start in ("researcher", "writer") or res.draft is None:
            d, u = run_writer(llm, h, a, res.brief, date_str, notes_for_next if start == "writer" else "")
            checks = G.layout_check(d, h.limits) + G.draft_claims_check(d, res.brief)
            st = G.layout_stats(d)
            record("writer", u, h.files_for("writer"), f"Headline {st['headline']} words, intro {st['intro']}, total {st['total']}.",
                   checks, {"claims": len(res.brief.claims)}, d.model_dump())
            res.draft = d

        # Edit
        e, u = run_editor(llm, h, a, res.brief, sources, res.draft, unsupported, notes if start == "editor" else "")
        checks = G.layout_check(e.article, h.limits) + G.draft_claims_check(e.article, res.brief)
        # Code-level safety net: every unsupported claim the article uses gets a high flag, whatever the model did.
        used = {cid for p in [e.article.intro, *e.article.body, e.article.closing] for cid in p.claim_ids}
        flagged = {f.claim_id for f in e.flags if f.severity == "high"}
        from .schemas import Flag

        for cid in sorted((unsupported & used) - flagged):
            e.flags.append(Flag(severity="high", type="Claim with no source", where="article", claim_id=cid,
                                text=f"The quote for claim {cid} was not found in its source page. Added by the source guardrail."))
        known = {c.id for c in res.brief.claims}
        for cid in sorted(used - known):
            e.flags.append(Flag(severity="high", type="Fact not in the brief", where="article", claim_id=cid,
                                text=f"The article cites claim {cid}, which the researcher never found. Added by the brief guardrail."))
        if not e.article.intro.claim_ids:
            e.flags.append(Flag(severity="high", type="Intro has no source", where="intro",
                                text="The intro cites no claim from the brief. Added by the source guardrail."))
        for i, p in enumerate(e.article.body, start=1):
            if not p.claim_ids and G.has_fact(p.text):
                e.flags.append(Flag(severity="medium", type="Paragraph has no source", where=f"paragraph {i}",
                                    text="This paragraph states facts but cites no claim. Added by the source guardrail."))
        for c in checks:
            if c["status"] == "fail" and c["name"] == "Layout and word limits":
                e.flags.append(Flag(severity="medium", type="Layout", where="article", text=c["detail"]))
        n_high = sum(1 for f in e.flags if f.severity == "high")
        record("editor", u, h.files_for("editor"), f"{len(e.edits_made)} edits, {len(e.flags)} flags ({n_high} high).",
               checks, {"draft_headline": res.draft.headline}, e.model_dump())
        res.edited = e
    except Exception as exc:
        usage = getattr(exc, "usage", None)  # tokens spent by a failed model call still count
        if usage is not None:
            res.cost_usd += usage.cost_usd
        res.error = f"{type(exc).__name__}: {exc}"
    res.seconds = round(time.time() - t_start, 2)
    return res


def article_text(e: EditedArticle | dict | None, with_flags: bool = True) -> str:
    """Plain text of an edited article, used for blind comparisons."""
    if e is None:
        return "(no article)"
    if isinstance(e, dict):
        e = EditedArticle.model_validate(e)
    a = e.article
    lines = [a.headline, a.dateline, "", a.intro.text, *[p.text for p in a.body], a.closing.text]
    if with_flags and e.flags:
        lines += [""] + [f"[flag {f.severity}: {f.type}] {f.text}" for f in e.flags]
    return "\n".join(lines)
