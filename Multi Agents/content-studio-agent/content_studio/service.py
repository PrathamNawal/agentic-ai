"""The core API. The Streamlit app, the REST API and the MCP server all call these functions.

Every rule lives here, not in an interface: approval needs acknowledged high
flags, reworks are limited, and harness changes go live only through adopt.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import evals, github, harness as H, improve, store, tracing
from sqlalchemy import update

from .config import DOMAINS, MAX_COST_PER_RUN_USD, get_settings
from .llm import agent_llm
from .orchestrator import pipeline
from .schemas import Assignment, Draft, EditedArticle, ResearchBrief, RunState as S, Source
from .state import MAX_REWORKS, REWORK_ENTRY, TransitionError, can_approve, check, open_high_flags


class NotFound(LookupError):
    pass


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


# ---------------------------------------------------------------- runs

def assign_story(topic: str, angle: str = "", domain: str = "civic", source_urls: list[str] | None = None, run_now: bool = True) -> dict:
    topic = (topic or "").strip()
    if len(topic) < 5:
        raise ValueError("Give the story a topic of at least 5 characters.")
    if domain not in DOMAINS:
        raise ValueError(f"Story type must be one of: {', '.join(DOMAINS)}.")
    urls = [u.strip() for u in (source_urls or []) if u and u.strip().startswith(("http://", "https://"))][:6]
    with store.session() as db:
        run = store.RunRow(id=store.new_id("r"), topic=topic[:300], angle=(angle or "").strip()[:1000], domain=domain,
                           source_urls=urls, state=S.ASSIGNED.value, mock=get_settings().mock)
        db.add(run)
        db.commit()
        run_id = run.id
    if run_now:
        process(run_id)
    return get_run(run_id)


def process(run_id: str) -> dict:
    """Run the pipeline from the run's current state to awaiting approval (or failed)."""
    db = store.session()
    try:
        run = db.get(store.RunRow, run_id)
        if run is None:
            raise NotFound(run_id)
        state = S(run.state)
        if state == S.ASSIGNED:
            start, notes = "researcher", ""
        elif state == S.REWORKING:
            start, notes = (run.rework or {}).get("agent", "writer"), (run.rework or {}).get("note", "")
        else:
            raise TransitionError(f"Run {run_id} is '{state.value}'; only assigned or reworking runs can be processed.")
        if (run.cost_usd or 0) >= MAX_COST_PER_RUN_USD:
            raise TransitionError(f"This story has already cost ${run.cost_usd:.2f}, the limit is ${MAX_COST_PER_RUN_USD:.2f}. Approve it or kill it.")
        target = {"researcher": S.RESEARCHING, "writer": S.DRAFTING, "editor": S.EDITING}[start]
        check(run.state, target)
        # Claim the run: if two callers race (app button and API task), only one moves it out of its state.
        claimed = db.execute(update(store.RunRow).where(store.RunRow.id == run_id, store.RunRow.state == state.value)
                             .values(state=target.value)).rowcount
        db.commit()
        if claimed != 1:
            raise TransitionError("Another request is already working on this story.")
        db.refresh(run)

        h = H.load(db)
        a = Assignment(topic=run.topic, angle=run.angle, domain=run.domain, source_urls=run.source_urls or [])
        sources = [Source.model_validate(s) for s in run.sources] if (run.sources and start != "researcher") else None
        brief = ResearchBrief.model_validate(run.brief) if (run.brief and start != "researcher") else None
        draft = Draft.model_validate(run.draft) if (run.draft and start == "editor") else None
        run.harness_version = h.version
        db.commit()

        trace = tracing.Trace("content-studio-story", run.id, {"topic": a.topic, "angle": a.angle, "domain": a.domain, "start": start},
                              {"harness_version": h.version, "rework_count": run.rework_count})

        def on_span(span, inputs, outputs):
            db.add(store.SpanRow(id=store.new_id("sp"), run_id=run.id, agent=span["agent"], model=span["model"], seconds=span["seconds"],
                                 tokens_in=span["tokens_in"], tokens_out=span["tokens_out"], cost_usd=span["cost_usd"],
                                 harness_files=span["harness_files"], summary=span["summary"], guardrails=span["guardrails"]))
            trace.span(span["agent"], span["model"], inputs, outputs, span["tokens_in"], span["tokens_out"], span["guardrails"])
            nxt = {"researcher": S.DRAFTING, "writer": S.EDITING}.get(span["agent"])
            if nxt and S(run.state) != nxt:
                run.state = check(run.state, nxt).value  # the Desk shows which agent is working
            db.commit()

        r = pipeline(a, h, agent_llm(), sources=sources, start=start, brief=brief, draft=draft, notes=notes, on_span=on_span)
        run.sources = [s.model_dump() for s in r.sources]
        run.brief = r.brief.model_dump() if r.brief else run.brief
        run.draft = r.draft.model_dump() if r.draft else run.draft
        run.guardrails = (run.guardrails or []) + r.guardrails if start != "researcher" else r.guardrails
        run.cost_usd = round((run.cost_usd or 0) + r.cost_usd, 5)
        run.seconds = round((run.seconds or 0) + r.seconds, 2)
        run.trace_id = trace.id or run.trace_id
        if r.error or not r.edited:
            run.state = S.FAILED.value
            run.error = r.error or "The pipeline produced no article."
        else:
            run.edited = r.edited.model_dump()
            run.acks = []
            run.error = ""
            run.state = check(run.state, S.AWAITING_APPROVAL).value
            run.ready_at = store.now()
        trace.end({"state": run.state, "flags": len(r.edited.flags) if r.edited else 0, "error": run.error})
        for g in r.guardrails:
            if g["status"] == "blocked":
                _add_failure(db, "guardrail", run_id=run.id, title=run.topic, domain=run.domain, agent=g.get("agent", "researcher"),
                             evidence=f"{g['name']}: {g['detail']}")
        db.commit()
        return _run_dict(run, db)
    finally:
        db.close()


def get_run(run_id: str) -> dict:
    with store.session() as db:
        run = db.get(store.RunRow, run_id)
        if run is None:
            raise NotFound(run_id)
        return _run_dict(run, db)


def list_runs(state: str | None = None, limit: int = 50) -> list[dict]:
    with store.session() as db:
        q = store.select(store.RunRow).order_by(store.RunRow.created_at.desc()).limit(limit)
        if state:
            q = q.where(store.RunRow.state == state)
        return [_run_summary(r) for r in db.scalars(q).all()]


def acknowledge_flag(run_id: str, index: int, acknowledged: bool = True) -> dict:
    with store.session() as db:
        run = _awaiting(db, run_id)
        flags = (run.edited or {}).get("flags", [])
        if not 0 <= index < len(flags):
            raise ValueError(f"Flag {index} does not exist.")
        acks = set(run.acks or [])
        acks.add(index) if acknowledged else acks.discard(index)
        run.acks = sorted(acks)
        db.commit()
        return _run_dict(run, db)


def approve(run_id: str, note: str = "") -> dict:
    with store.session() as db:
        run = db.get(store.RunRow, run_id)
        if run is None:
            raise NotFound(run_id)
        ok, why = can_approve(run.state, (run.edited or {}).get("flags", []), run.acks or [])
        if not ok:
            raise TransitionError(why)
        run.state = check(run.state, S.APPROVED).value
        run.decision = _decision(run, "approve", note)
        db.commit()
        tracing.log_decision(run.trace_id, "approve", note)
        return _run_dict(run, db)


def rework(run_id: str, agent: str, note: str, run_now: bool = True) -> dict:
    if agent not in REWORK_ENTRY:
        raise ValueError("Send rework to the researcher, the writer or the editor.")
    if len((note or "").strip()) < 5:
        raise ValueError("Write a note that says what should change.")
    with store.session() as db:
        run = _awaiting(db, run_id)
        if run.rework_count >= MAX_REWORKS:
            raise TransitionError(f"This story has been reworked {MAX_REWORKS} times. Approve it or kill it.")
        run.state = check(run.state, S.REWORKING).value
        run.rework = {"agent": agent, "note": note.strip()}
        run.rework_count += 1
        run.decision = _decision(run, "rework", note, agent=agent)
        _add_failure(db, "rework", run_id=run.id, title=run.topic, domain=run.domain, agent=agent, evidence=f"Editor's rework note to the {agent}: {note.strip()}")
        db.commit()
        tracing.log_decision(run.trace_id, "rework", f"{agent}: {note}")
    return process(run_id) if run_now else get_run(run_id)


def kill(run_id: str, reason: str) -> dict:
    if len((reason or "").strip()) < 3:
        raise ValueError("Give a reason for killing the story.")
    with store.session() as db:
        run = db.get(store.RunRow, run_id)
        if run is None:
            raise NotFound(run_id)
        run.state = check(run.state, S.KILLED).value
        run.decision = _decision(run, "kill", reason)
        _add_failure(db, "kill", run_id=run.id, title=run.topic, domain=run.domain, agent="researcher", evidence=f"Editor killed the story: {reason.strip()}")
        db.commit()
        tracing.log_decision(run.trace_id, "kill", reason)
        return _run_dict(run, db)


def retry(run_id: str, run_now: bool = True) -> dict:
    """Run a failed story again from the step it was on. Does not count as a rework."""
    with store.session() as db:
        run = db.get(store.RunRow, run_id)
        if run is None:
            raise NotFound(run_id)
        if run.state != S.FAILED.value:
            raise TransitionError(f"Only a failed story can be retried; this one is '{run.state}'.")
        agent = (run.rework or {}).get("agent") if run.rework else None
        if not agent or not run.brief:
            agent = "researcher" if not run.brief else ("writer" if not run.draft else "editor")
        run.rework = {"agent": agent, "note": (run.rework or {}).get("note", "")}
        run.state = check(run.state, S.REWORKING).value
        db.commit()
    return process(run_id) if run_now else get_run(run_id)


def _awaiting(db, run_id: str):
    run = db.get(store.RunRow, run_id)
    if run is None:
        raise NotFound(run_id)
    if run.state != S.AWAITING_APPROVAL.value:
        raise TransitionError(f"Run {run_id} is '{run.state}', not awaiting approval.")
    return run


def _decision(run, action: str, note: str, **extra) -> dict:
    at = store.now()
    ready = _aware(run.ready_at)
    return {"action": action, "note": (note or "").strip(), "at": at.isoformat(),
            "review_seconds": round((at - ready).total_seconds(), 1) if ready else None, **extra}


def _run_summary(r) -> dict:
    flags = (r.edited or {}).get("flags", [])
    return {"id": r.id, "topic": r.topic, "domain": r.domain, "state": r.state, "created_at": _aware(r.created_at).isoformat(),
            "flags": len(flags), "high_flags": sum(1 for f in flags if f.get("severity") == "high"),
            "cost_usd": r.cost_usd, "seconds": r.seconds, "decision": (r.decision or {}).get("action", ""), "mock": r.mock}


def _run_dict(r, db) -> dict:
    d = _run_summary(r)
    flags = (r.edited or {}).get("flags", [])
    ok, why = can_approve(r.state, flags, r.acks or [])
    spans = db.scalars(store.select(store.SpanRow).where(store.SpanRow.run_id == r.id).order_by(store.SpanRow.started_at)).all()
    d.update(angle=r.angle, source_urls=r.source_urls, harness_version=r.harness_version, sources=r.sources, brief=r.brief,
             draft=r.draft, edited=r.edited, guardrails=r.guardrails, acks=r.acks or [], open_high_flags=open_high_flags(flags, r.acks or []),
             can_approve=ok, approve_blocker=why, decision=r.decision, rework=r.rework, rework_count=r.rework_count, error=r.error,
             trace_id=r.trace_id, spans=[{"agent": s.agent, "model": s.model, "seconds": s.seconds, "tokens_in": s.tokens_in, "tokens_out": s.tokens_out,
                                          "cost_usd": s.cost_usd, "harness_files": s.harness_files, "summary": s.summary, "guardrails": s.guardrails}
                                         for s in spans])
    return d


# ---------------------------------------------------------------- failures and improvement

def _add_failure(db, kind: str, *, title: str, domain: str, agent: str, evidence: str, run_id: str = "", story_id: str = "") -> None:
    if story_id:
        open_dupe = db.scalars(store.select(store.FailureRow).where(store.FailureRow.story_id == story_id, store.FailureRow.status.in_(["new", "running", "ready"]))).first()
        if open_dupe:
            open_dupe.evidence = evidence
            return
    db.add(store.FailureRow(id=store.new_id("f"), kind=kind, run_id=run_id, story_id=story_id, title=title[:300], domain=domain, agent=agent, evidence=evidence[:2000]))


def list_failures(status: str | None = None) -> list[dict]:
    with store.session() as db:
        q = store.select(store.FailureRow).order_by(store.FailureRow.created_at.desc())
        if status:
            q = q.where(store.FailureRow.status == status)
        out = []
        for f in db.scalars(q).all():
            p = db.scalars(store.select(store.ProposalRow).where(store.ProposalRow.failure_id == f.id).order_by(store.ProposalRow.created_at.desc())).first()
            out.append({"id": f.id, "kind": f.kind, "run_id": f.run_id, "story_id": f.story_id, "title": f.title, "domain": f.domain, "agent": f.agent,
                        "evidence": f.evidence, "status": f.status, "created_at": _aware(f.created_at).isoformat(), "proposal_id": p.id if p else ""})
        return out


def dismiss_failure(failure_id: str) -> None:
    with store.session() as db:
        f = db.get(store.FailureRow, failure_id)
        if f is None:
            raise NotFound(failure_id)
        f.status = "dismissed"
        db.commit()


def run_improvement(failure_id: str) -> dict:
    with store.session() as db:
        f = db.get(store.FailureRow, failure_id)
        if f is None:
            raise NotFound(failure_id)
        if f.status not in ("new", "rejected"):
            raise TransitionError(f"This failure is '{f.status}'. Only new or rejected failures can start a round.")
        busy = db.scalars(store.select(store.FailureRow).where(store.FailureRow.status == "ready")).first()
        if busy:
            raise TransitionError("Another proposal is waiting for your decision. One change per round: decide that one first.")
        if not f.story_id:
            run = db.get(store.RunRow, f.run_id)
            if not run or not run.sources:
                raise TransitionError("This failure's story has no saved sources to re-run.")
        busy = db.scalars(store.select(store.FailureRow).where(store.FailureRow.status == "running")).first()
        if busy:
            raise TransitionError("An improvement round is already running. Wait for it to finish.")
        prev = f.status
        claimed = db.execute(update(store.FailureRow).where(store.FailureRow.id == failure_id, store.FailureRow.status == prev)
                             .values(status="running")).rowcount
        db.commit()
        if claimed != 1:
            raise TransitionError("Another request already started a round for this failure.")
    try:
        pid = improve.run_round(failure_id)
    except Exception:
        with store.session() as db:
            db.get(store.FailureRow, failure_id).status = prev
            db.commit()
        raise
    return get_proposal(pid)


def get_proposal(proposal_id: str) -> dict:
    with store.session() as db:
        p = db.get(store.ProposalRow, proposal_id)
        if p is None:
            raise NotFound(proposal_id)
        d = {c.name: getattr(p, c.name) for c in p.__table__.columns} | {"created_at": _aware(p.created_at).isoformat()}
        if not p.owner_pick:  # stay blind until the owner has picked
            d["b_is_proposed"] = None
            d["improver_pick"] = ""
            d["improver_why"] = ""
        return d


def record_pick(proposal_id: str, pick: str) -> dict:
    if pick not in ("A", "B"):
        raise ValueError("Pick A or B.")
    with store.session() as db:
        p = db.get(store.ProposalRow, proposal_id)
        if p is None:
            raise NotFound(proposal_id)
        if p.status != "ready":
            raise TransitionError(f"This proposal is '{p.status}'.")
        if p.owner_pick:
            raise TransitionError("You already picked. The pick is blind, so it can't be changed.")
        p.owner_pick = pick
        db.commit()
    return get_proposal(proposal_id)


def adopt_proposal(proposal_id: str) -> dict:
    with store.session() as db:
        p = db.get(store.ProposalRow, proposal_id)
        if p is None:
            raise NotFound(proposal_id)
        if p.status != "ready":
            raise TransitionError(f"This proposal is '{p.status}'.")
        proposed_letter = "B" if p.b_is_proposed else "A"
        if p.owner_pick != proposed_letter:
            raise TransitionError("Pick the better output first. You can only adopt a change whose output you picked.")
        if any(m["worse"] for m in p.metrics):
            raise TransitionError("A score got worse with this change. Reject it.")
        if not any(m["better"] for m in p.metrics if m["name"].startswith("Test set")):
            raise TransitionError("The change did not improve the test set. Reject it, or add the failing story to the test set first.")
        if H.load(db).version != p.base_version:
            raise TransitionError("The harness changed after this round ran, so its edits could undo that change. Reject it and run a new round.")
        f = db.get(store.FailureRow, p.failure_id)
        edits = p.composition["edits"]
        p.status = "adopted"
        f.status = "adopted"
        if p.composition.get("lesson"):
            db.add(store.LessonRow(id=store.new_id("l"), domain=f.domain, text=p.composition["lesson"][:500], source=f.title))
        # One commit: the harness edits, the lesson and both statuses land together.
        H.save_files(edits, source="improve", note=f"Proposal {p.id}: {p.composition['root_cause'][:200]}", db=db)
        if github.enabled():
            try:
                p.pr_url = github.open_pull_request(
                    branch=f"harness/{p.id}", title=f"Harness: {p.composition['root_cause'][:60]}",
                    body=f"Root cause: {p.composition['root_cause']}\n\nLesson: {p.composition.get('lesson', '')}\n\nOpened by the Content Studio improvement loop.",
                    files={e['path']: e['content'] for e in edits})
                db.commit()
            except Exception as exc:  # the change is live in the app either way
                p.pr_url = f"Pull request failed: {exc}"
                db.commit()
    return get_proposal(proposal_id)


def reject_proposal(proposal_id: str) -> dict:
    with store.session() as db:
        p = db.get(store.ProposalRow, proposal_id)
        if p is None:
            raise NotFound(proposal_id)
        if p.status != "ready":
            raise TransitionError(f"This proposal is '{p.status}'.")
        p.status = "rejected"
        db.get(store.FailureRow, p.failure_id).status = "rejected"
        db.commit()
    return get_proposal(proposal_id)


# ---------------------------------------------------------------- harness and lessons

def harness_files() -> list[dict]:
    repo = H.read_repo_files()
    live = H.load()
    return [{"path": p, "content": live.files[p], "repo_content": repo.get(p, ""), "edited": live.files[p] != repo.get(p)} for p in sorted(live.files)]


def harness_version() -> str:
    return H.load().version


def save_harness_file(path: str, content: str, note: str = "") -> None:
    H.save_files([{"path": path, "content": content}], source="manual", note=note or "Edited in the Control room")


def revert_harness_file(path: str) -> None:
    H.revert_file(path)


def list_lessons() -> list[dict]:
    with store.session() as db:
        rows = db.scalars(store.select(store.LessonRow).order_by(store.LessonRow.created_at.desc())).all()
        return [{"id": r.id, "domain": r.domain, "text": r.text, "source": r.source, "retired": r.retired, "created_at": _aware(r.created_at).isoformat()} for r in rows]


def set_lesson_retired(lesson_id: str, retired: bool) -> None:
    with store.session() as db:
        r = db.get(store.LessonRow, lesson_id)
        if r is None:
            raise NotFound(lesson_id)
        r.retired = retired
        db.commit()


# ---------------------------------------------------------------- evals

def run_evals() -> dict:
    h = H.load()
    llm = agent_llm()
    results, summary = evals.run_all(h, llm)
    with store.session() as db:
        row = store.EvalRunRow(id=store.new_id("ev"), harness_version=h.version, results=results, summary=summary, mock=llm.model == "mock")
        db.add(row)
        for r in results:
            if not r["passed"] and r["split"] == "test":  # the hold-out is never sent to the improvement loop
                why = []
                if r["error"]:
                    why.append(f"Error: {r['error']}")
                if r["sourcing"] < 1:
                    why.append(f"Claim sourcing {r['sourcing_text']}")
                if not r["layout"]:
                    why.append(f"Layout: {r['layout_text']}")
                if r["missing"]:
                    why.append("Missing flag: " + ", ".join(r["missing"]))
                agent = "editor" if r["missing"] else ("writer" if not r["layout"] else "researcher")
                _add_failure(db, "eval_fail", story_id=r["id"], title=r["topic"], domain=r["domain"], agent=agent, evidence="Eval failed. " + ". ".join(why) + ".")
        db.commit()
        return {"id": row.id, "harness_version": h.version, "results": results, "summary": summary, "created_at": store.now().isoformat()}


def latest_eval() -> dict | None:
    with store.session() as db:
        row = db.scalars(store.select(store.EvalRunRow).order_by(store.EvalRunRow.created_at.desc())).first()
        if not row:
            return None
        return {"id": row.id, "harness_version": row.harness_version, "results": row.results, "summary": row.summary, "created_at": _aware(row.created_at).isoformat()}


# ---------------------------------------------------------------- overview

def overview(days: int = 7) -> dict:
    since = store.now() - timedelta(days=days)
    with store.session() as db:
        runs = [r for r in db.scalars(store.select(store.RunRow)).all() if _aware(r.created_at) >= since]
        decided = [r for r in runs if r.decision]
        first_pass = [r for r in runs if r.state == S.APPROVED.value and r.rework_count == 0]
        closed = [r for r in runs if r.state in (S.APPROVED.value, S.KILLED.value) or r.rework_count > 0]
        reviews = [r.decision.get("review_seconds") for r in decided if r.decision.get("review_seconds")]
        made = [r for r in runs if r.edited]
        open_failures = db.scalars(store.select(store.FailureRow).where(store.FailureRow.status.in_(["new", "running", "ready"]))).all()
        adopted = db.scalars(store.select(store.ProposalRow).where(store.ProposalRow.status == "adopted").order_by(store.ProposalRow.created_at.desc())).all()
        return {
            "stories": len(runs), "decided": len(decided),
            "go_rate": round(len(first_pass) / len(closed), 3) if closed else None,
            "cost_per_article": round(sum(r.cost_usd for r in made) / len(made), 4) if made else None,
            "review_seconds": round(sum(reviews) / len(reviews), 1) if reviews else None,
            "guardrail_blocks": sum(1 for r in runs for g in (r.guardrails or []) if g.get("status") == "blocked"),
            "open_failures": len(open_failures),
            "rounds": [{"id": p.id, "root_cause": p.composition.get("root_cause", ""), "files": [e["path"] for e in p.composition.get("edits", [])],
                        "metrics": p.metrics, "at": _aware(p.created_at).isoformat()} for p in adopted[:10]],
            "mock": get_settings().mock, "tracing": tracing.enabled(), "github_prs": github.enabled(),
        }
