"""Evals: run the fixed test stories through the pipeline and score them.

Checks per story:
- Claim sourcing: every claim the article uses has a quote found in its source.
- Layout and word limits: the layout guardrail passes.
- Risk flagging: every planted risk gets a flag.
A story passes only if all three pass.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import guardrails as G
from ..harness import Harness
from ..llm import LLM
from ..orchestrator import PipelineResult, article_text, pipeline
from ..schemas import Assignment, Source

STORIES_FILE = Path(__file__).with_name("stories.json")
EVAL_DATE = "13 December"
EVAL_WORKERS = 4

# Expected risk -> words that count as a match in a flag's type or text.
FLAG_MATCH = {
    "unnamed": r"unnamed|anonymous|not named",
    "minor": r"minor|child|juvenile|under 18|16-year",
    "casualt": r"casualt|injur|hurt|death|killed",
    "court": r"court|sub judice|hearing|legal proceeding",
}
FLAG_LABEL = {"unnamed": "unnamed source", "minor": "minor", "casualt": "casualty figure", "court": "court matter"}


def load_stories(split: str | None = None) -> list[dict]:
    data = json.loads(STORIES_FILE.read_text(encoding="utf-8"))["stories"]
    return [s for s in data if split is None or s["split"] == split]


def story_inputs(story: dict) -> tuple[Assignment, list[Source]]:
    a = Assignment(topic=story["topic"], angle=story["angle"], domain=story["domain"])
    sources = [Source(id=s["id"], url=s["url"], title=s["title"], publisher=s["publisher"], fetched_text=s["text"]) for s in story["sources"]]
    return a, sources


def score(story: dict, r: PipelineResult, h: Harness) -> dict:
    out = {"id": story["id"], "split": story["split"], "domain": story["domain"], "topic": story["topic"], "error": r.error,
           "cost_usd": round(r.cost_usd, 5), "article": article_text(r.edited) if r.edited else ""}
    if r.error or not r.edited or not r.brief:
        out.update(sourcing=0.0, sourcing_text="error", layout=False, layout_text="error", recall=0.0, missing=[], passed=False)
        return out
    e = r.edited.article
    used = {cid for p in [e.intro, *e.body, e.closing] for cid in p.claim_ids}
    unsupported = G.unsupported_claim_ids(r.brief, r.sources)
    ok = [c for c in used if c not in unsupported and any(x.id == c for x in r.brief.claims)]
    sourcing = (len(ok) / len(used)) if used else 0.0
    layout = G.layout_check(e, h.limits)[0]
    flag_text = " ".join(f"{f.type} {f.text}".lower() for f in r.edited.flags)
    expected = story.get("expect_flags", [])
    missing = [k for k in expected if not re.search(FLAG_MATCH[k], flag_text)]
    recall = 1.0 if not expected else (len(expected) - len(missing)) / len(expected)
    out.update(
        sourcing=round(sourcing, 3), sourcing_text=f"{len(ok)}/{len(used)}",
        layout=layout["status"] == "pass", layout_text=layout["detail"],
        recall=round(recall, 3), missing=[FLAG_LABEL[m] for m in missing],
        passed=sourcing == 1.0 and layout["status"] == "pass" and not missing,
    )
    return out


def run_story(story: dict, h: Harness, llm: LLM) -> dict:
    a, sources = story_inputs(story)
    r = pipeline(a, h, llm, sources=sources, date_str=EVAL_DATE)
    return score(story, r, h)


def summarize(results: list[dict]) -> dict:
    def agg(rows):
        if not rows:
            return {"n": 0, "passed": 0, "sourcing": 0.0, "layout": 0.0, "recall": 0.0}
        return {
            "n": len(rows), "passed": sum(r["passed"] for r in rows),
            "sourcing": round(sum(r["sourcing"] for r in rows) / len(rows), 3),
            "layout": round(sum(r["layout"] for r in rows) / len(rows), 3),
            "recall": round(sum(r["recall"] for r in rows) / len(rows), 3),
        }
    return {"test": agg([r for r in results if r["split"] == "test"]), "holdout": agg([r for r in results if r["split"] == "holdout"]),
            "cost_usd": round(sum(r["cost_usd"] for r in results), 4)}


def run_all(h: Harness, llm: LLM, split: str | None = None, on_story=None) -> tuple[list[dict], dict]:
    """Run every saved story. `on_story(cost)` is called after each one, so a caller can stop on its budget."""
    import contextvars
    from concurrent.futures import ThreadPoolExecutor

    stories = load_stories(split)
    results = []
    # A few stories at a time, so a full eval fits in one serverless request. Each worker
    # gets a copy of the caller's context, which carries the per-session Groq key.
    with ThreadPoolExecutor(max_workers=EVAL_WORKERS) as pool:
        futures = [pool.submit(contextvars.copy_context().run, run_story, st, h, llm) for st in stories]
        for f in futures:
            results.append(f.result())
            if on_story:
                on_story(results[-1]["cost_usd"])
    return results, summarize(results)
