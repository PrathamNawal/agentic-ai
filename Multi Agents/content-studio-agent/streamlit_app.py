"""Content Studio web app: the Desk (for the editor) and the Control room (for the agent owner).

    streamlit run streamlit_app.py

A thin layer over content_studio.service. Rules, such as needing every high
flag acknowledged before approval, are enforced in the core, not here.
"""

from __future__ import annotations

import hmac
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from content_studio import service  # noqa: E402
from content_studio.config import DOMAINS, get_settings, use_session_groq_key  # noqa: E402
from content_studio.harness import InvalidEdit  # noqa: E402
from content_studio.orchestrator import article_text  # noqa: E402
from content_studio.state import MAX_REWORKS, TransitionError  # noqa: E402

st.set_page_config(page_title="Content Studio", page_icon="📰", layout="wide")

SEV_ICON = {"high": "🔴", "medium": "🟠", "info": "🔵"}
STATE_LABEL = {
    "assigned": "Assigned", "researching": "Researching", "drafting": "Drafting", "editing": "Editing",
    "awaiting_approval": "Needs your decision", "approved": "Approved", "reworking": "Reworking",
    "killed": "Killed", "failed": "Failed",
}


# ---------------------------------------------------------------- access

@st.cache_resource
def app_version() -> str:
    """The commit this deployment runs, so it is clear whether a fix has gone live."""
    import subprocess

    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                              cwd=Path(__file__).resolve().parent).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def groq_key_box():
    """Each person brings their own Groq key. It stays in this browser session only."""
    use_session_groq_key(st.session_state.get("groq_key"))
    s = get_settings()
    with st.sidebar:
        st.caption(f"Version {app_version()}")
        if s.groq_key_source == "server":
            st.caption("Agents: real (the app's own Groq key).")
            return
        st.markdown("**Groq API key**")
        if s.groq_key_source == "session":
            st.caption("Real agents are on, with your key. It is kept only for this browser session and never saved.")
            if st.button("Forget my key", use_container_width=True):
                st.session_state.pop("groq_key", None)
                st.rerun()
            return
        with st.form("groq-key", clear_on_submit=True):
            key = st.text_input("Key", type="password", placeholder="gsk_...", label_visibility="collapsed")
            if st.form_submit_button("Use real agents", use_container_width=True):
                if not key.strip().startswith("gsk_"):
                    st.error("A Groq key starts with gsk_. Create one at console.groq.com/keys.")
                else:
                    st.session_state.groq_key = key.strip()
                    st.rerun()
        st.caption("Without a key the app runs in demo mode. Your key stays in this browser session only: it is never saved or logged.")


def gate() -> bool:
    s = get_settings()
    pw = s.app_password
    if not pw:
        if s.groq_key_source != "server":
            return True  # nobody can spend the app owner's credit, so it may run open
        st.title("Content Studio")
        st.error("Set APP_PASSWORD in the app's secrets. The app's own Groq key would let anyone with the link spend your credit, "
                 "so it will not run without a password. Or remove GROQ_API_KEY from the secrets and let each person enter their own key.")
        return False
    if st.session_state.get("authed"):
        return True
    st.title("Content Studio")
    tries = st.session_state.get("tries", 0)
    if tries >= 5:
        st.error("Too many wrong passwords. Reload the page to try again.")
        return False
    with st.form("login"):
        given = st.text_input("Password", type="password")
        if st.form_submit_button("Open", type="primary"):
            if hmac.compare_digest(given.encode(), pw.encode()):
                st.session_state.authed = True
                st.rerun()
            st.session_state.tries = tries + 1
            st.error("That password is wrong.")
    return False


def act(fn, *args, ok: str = "", **kwargs):
    """Call the core and show its rule errors as plain messages."""
    try:
        out = fn(*args, **kwargs)
        if ok:
            st.toast(ok)
        return out
    except (TransitionError, ValueError, InvalidEdit, service.NotFound) as exc:
        st.error(str(exc))
    return None


def banner():
    s = get_settings()
    if s.mock:
        st.info("**Demo mode.** The agents are offline stand-ins working on sample sources. Every flow works; the writing is not real. "
                "Enter your Groq API key in the sidebar to use the real agents.", icon="🧪")


# ---------------------------------------------------------------- Desk

def desk():
    banner()
    st.title("Desk")
    left, right = st.columns([1, 2.2], gap="large")
    with left:
        with st.expander("Assign a story", expanded=not service.list_runs(limit=1)):
            with st.form("assign", clear_on_submit=True):
                topic = st.text_input("Topic", placeholder="BBMP desilting of stormwater drains before monsoon")
                angle = st.text_area("Angle", placeholder="Is the work on time, and which wards are behind?", height=80)
                domain = st.selectbox("Story type", DOMAINS)
                urls = st.text_area("Source links (optional, one per line)", height=70)
                if st.form_submit_button("Assign", type="primary", use_container_width=True):
                    with st.spinner("Researching, writing and editing. This takes up to a minute."):
                        run = act(service.assign_story, topic, angle, domain, urls.splitlines())
                    if run:
                        st.session_state.run_id = run["id"]
                        st.rerun()
        inbox(left)
    with right:
        rid = st.session_state.get("run_id")
        if rid:
            story(rid)
        else:
            st.markdown("#### Pick a story on the left, or assign one.")


def inbox(col):
    runs = service.list_runs(limit=60)
    waiting = [r for r in runs if r["state"] == "awaiting_approval"]
    rest = [r for r in runs if r["state"] != "awaiting_approval"]
    col.markdown(f"#### Needs your decision · {len(waiting)}")
    if not waiting:
        col.caption("Nothing waiting.")
    for r in waiting:
        _inbox_row(col, r)
    if rest:
        col.markdown("#### Recent")
        for r in rest[:20]:
            _inbox_row(col, r)


def _inbox_row(col, r):
    flags = f" · {SEV_ICON['high']} {r['high_flags']}" if r["high_flags"] else ""
    label = f"**{r['topic'][:70]}**  \n{r['domain']} · {STATE_LABEL.get(r['state'], r['state'])}{flags}"
    current = st.session_state.get("run_id") == r["id"]
    if col.button(label, key=f"pick-{r['id']}", use_container_width=True, type="primary" if current else "secondary"):
        st.session_state.run_id = r["id"]
        st.rerun()


def story(rid: str):
    try:
        r = service.get_run(rid)
    except service.NotFound:
        st.session_state.pop("run_id", None)
        st.rerun()
    st.caption(f"{r['domain'].title()} · {STATE_LABEL.get(r['state'], r['state'])} · run {r['id']} · "
               f"{r['seconds']:.0f}s · ${r['cost_usd']:.3f} · harness {r['harness_version']}")
    if r["state"] == "failed":
        st.error(f"The pipeline stopped: {r['error']}")
        if st.button("Retry", type="primary"):
            with st.spinner("Running it again…"):
                act(service.retry, rid)
            st.rerun()
    if r["state"] in ("assigned", "reworking") and st.button("Run the agents now", type="primary"):
        with st.spinner("Working…"):
            act(service.process, rid)
        st.rerun()
    if not r["edited"]:
        st.info("No article yet.")
        return

    art = r["edited"]["article"]
    flags = r["edited"]["flags"]
    a_col, f_col = st.columns([1.6, 1], gap="large")
    with a_col:
        st.markdown(f"## {art['headline']}")
        st.markdown(f"**{art['dateline']}** {art['intro']['text']}")
        flagged = {f["where"] for f in flags}
        for i, p in enumerate(art["body"], start=1):
            where = f"paragraph {i}"
            mark = " 🚩" if where in flagged else ""
            st.markdown(p["text"] + mark)
        if (art.get("closing") or {}).get("text"):
            st.markdown(art["closing"]["text"])
        with st.expander("Sources and claims"):
            for s in r["sources"]:
                st.markdown(f"- **{s['id']}** [{s['title']}]({s['url']})")
            for c in (r["brief"] or {}).get("claims", []):
                st.markdown(f"- `{c['id']}` {c['text']}  \n  _“{c['quote']}”_ ({', '.join(c['source_ids'])})")
        if r["edited"].get("edits_made"):
            with st.expander("What the editor changed"):
                for e in r["edited"]["edits_made"]:
                    st.markdown(f"- {e}")
    with f_col:
        st.markdown(f"#### Flags · {len(flags)}")
        if not flags:
            st.caption("The editor raised no flags.")
        decided = r["state"] != "awaiting_approval"
        for i, f in enumerate(flags):
            with st.container(border=True):
                st.markdown(f"{SEV_ICON.get(f['severity'], '')} **{f['type']}** · {f['where']}  \n{f['text']}")
                if f["severity"] == "high":
                    checked = st.checkbox("I checked this", value=i in r["acks"], key=f"ack-{rid}-{i}", disabled=decided)
                    if checked != (i in r["acks"]):
                        act(service.acknowledge_flag, rid, i, checked)
                        st.rerun()
        decide(r)


def decide(r):
    rid = r["id"]
    if r["state"] != "awaiting_approval":
        d = r.get("decision") or {}
        if d:
            st.success(f"Decision: **{d['action']}**" + (f" — {d['note']}" if d.get("note") else ""))
        return
    st.markdown("#### Your decision")
    if st.button("Approve", type="primary", use_container_width=True, disabled=not r["can_approve"], help=r["approve_blocker"] or None):
        act(service.approve, rid, ok="Approved")
        st.rerun()
    if not r["can_approve"]:
        st.caption(r["approve_blocker"])
    with st.popover("Rework", use_container_width=True, disabled=r["rework_count"] >= MAX_REWORKS):
        agent = st.radio("Send back to", ["writer", "researcher", "editor"], horizontal=True, key=f"rw-agent-{rid}")
        note = st.text_area("What should change?", key=f"rw-note-{rid}")
        if st.button("Send back", key=f"rw-go-{rid}"):
            with st.spinner(f"The {agent} is reworking it…"):
                act(service.rework, rid, agent, note, ok="Reworked")
            st.rerun()
    if r["rework_count"]:
        st.caption(f"Reworked {r['rework_count']} of {MAX_REWORKS} times.")
    with st.popover("Kill", use_container_width=True):
        reason = st.text_area("Why kill it?", key=f"kill-{rid}")
        if st.button("Kill story", key=f"kill-go-{rid}"):
            act(service.kill, rid, reason, ok="Killed")
            st.rerun()


# ---------------------------------------------------------------- Control room

def control_room():
    banner()
    st.title("Control room")
    tabs = st.tabs(["Overview", "Improve", "Harness", "Lessons", "Run trace", "Evals"])
    with tabs[0]:
        overview_tab()
    with tabs[1]:
        improve_tab()
    with tabs[2]:
        harness_tab()
    with tabs[3]:
        lessons_tab()
    with tabs[4]:
        trace_tab()
    with tabs[5]:
        evals_tab()


def _pct(x):
    return "—" if x is None else f"{x:.0%}"


def overview_tab():
    o = service.overview()
    c = st.columns(5)
    c[0].metric("Stories, 7 days", o["stories"])
    c[1].metric("Go rate (first pass)", _pct(o["go_rate"]), help="Approved with no rework, out of stories you closed or reworked.")
    c[2].metric("Cost per article", "—" if o["cost_per_article"] is None else f"${o['cost_per_article']:.3f}")
    c[3].metric("Your review time", "—" if o["review_seconds"] is None else f"{o['review_seconds'] / 60:.1f} min")
    c[4].metric("Open failures", o["open_failures"])
    st.caption(f"Tracing to Opik: {'on' if o['tracing'] else 'off (set OPIK_API_KEY)'} · "
               f"Harness PRs to GitHub: {'on' if o['github_prs'] else 'off (set GITHUB_TOKEN and GITHUB_REPO)'} · "
               f"Guardrail blocks: {o['guardrail_blocks']}")
    ev = service.latest_eval()
    if ev:
        t, h = ev["summary"]["test"], ev["summary"]["holdout"]
        st.markdown(f"**Latest evals** (harness {ev['harness_version']}): test {t['passed']}/{t['n']} passing · "
                    f"hold-out {h['passed']}/{h['n']} · flag recall {_pct(t['recall'])} · sourcing {_pct(t['sourcing'])}")
    st.markdown("#### Adopted harness changes")
    if not o["rounds"]:
        st.caption("None yet. Run an improvement round from the Improve tab.")
    for rd in o["rounds"]:
        st.markdown(f"- **{rd['root_cause'][:140]}** · {', '.join(rd['files'])} · {rd['at'][:10]}")


def improve_tab():
    fs = [f for f in service.list_failures() if f["status"] in ("new", "running", "ready", "rejected")]
    st.caption("Every rework, kill, guardrail block and failed eval lands here. A round finds the root cause, "
               "tries a general fix and a story-type fix, and shows you two outputs blind. You adopt or reject.")
    if not fs:
        st.success("Inbox empty. Run the evals or decide on stories to fill it.")
        return
    left, right = st.columns([1, 2], gap="large")
    with left:
        for f in fs:
            tag = {"new": "", "running": " · ⚙️ round running", "ready": " · ⏳ waiting for you", "rejected": " · rejected"}[f["status"]]
            if st.button(f"**{f['title'][:60]}**  \n{f['kind']} · {f['domain']} · {f['agent']}{tag}", key=f"f-{f['id']}", use_container_width=True,
                         type="primary" if st.session_state.get("failure_id") == f["id"] else "secondary"):
                st.session_state.failure_id = f["id"]
                st.rerun()
    with right:
        fid = st.session_state.get("failure_id")
        f = next((x for x in fs if x["id"] == fid), None)
        if not f:
            st.markdown("#### Pick a failure on the left.")
            return
        st.markdown(f"#### {f['title']}")
        st.markdown(f"**Evidence.** {f['evidence']}")
        if f["status"] == "running":
            st.info("An improvement round is running for this failure.")
            return
        if f["status"] in ("new", "rejected"):
            c1, c2 = st.columns(2)
            if c1.button("Run improvement round", type="primary", use_container_width=True):
                with st.spinner("Reference run, two candidate fixes, probes, composition, final run and evals…"):
                    act(service.run_improvement, f["id"])
                st.rerun()
            if c2.button("Dismiss", use_container_width=True):
                act(service.dismiss_failure, f["id"])
                st.rerun()
            return
        proposal(service.get_proposal(f["proposal_id"]))


def proposal(p):
    comp = p["composition"]
    st.markdown(f"**Root cause** ({comp.get('confidence', '')} confidence, {comp.get('agent', '')}): {comp.get('root_cause', '')}")
    with st.expander("Candidates tried"):
        for c in p["candidates"]:
            st.markdown(f"- **{c['kind']}**: {c['rationale']}")
    st.markdown("**Proposed change**")
    for d in p["diffs"]:
        st.code("\n".join(d["lines"]) or "(no change)", language="diff")
        st.caption(d["path"] + (" · new file" if d.get("new_file") else ""))
    st.markdown("**Which output is better?** You see them blind, in a random order.")
    for col, letter, text in zip(st.columns(2), "AB", (p["output_a"], p["output_b"])):
        with col:
            st.markdown(f"**{letter}**")
            with st.container(border=True, height=340):
                st.text(text)
    if not p["owner_pick"]:
        c1, c2 = st.columns(2)
        if c1.button("A is better", use_container_width=True):
            act(service.record_pick, p["id"], "A")
            st.rerun()
        if c2.button("B is better", use_container_width=True):
            act(service.record_pick, p["id"], "B")
            st.rerun()
        return
    proposed = "B" if p["b_is_proposed"] else "A"
    st.markdown(f"You picked **{p['owner_pick']}**. The improver picked **{p['improver_pick']}** ({p['improver_why']}). "
                f"The proposed harness made **{proposed}**.")
    st.markdown("**Regression check**")
    st.dataframe([{"Metric": m["name"], "Before": m["before"], "After": m["after"],
                   "": "▲ better" if m["better"] else ("▼ worse" if m["worse"] else "")} for m in p["metrics"]],
                 hide_index=True, use_container_width=True)
    st.caption(f"Budget used: {p['ledger'].get('runs')} runs, {p['ledger'].get('sessions')} sessions, ${p['ledger'].get('cost_usd', 0):.3f}")
    if comp.get("lesson"):
        st.markdown(f"**Lesson to save:** {comp['lesson']}")
    c1, c2 = st.columns(2)
    if c1.button("Adopt", type="primary", use_container_width=True, disabled=p["owner_pick"] != proposed,
                 help=None if p["owner_pick"] == proposed else "You preferred the current harness's output."):
        out = act(service.adopt_proposal, p["id"], ok="Adopted. The new harness is live.")
        if out and out.get("pr_url"):
            st.session_state.last_pr = out["pr_url"]
        st.rerun()
    if c2.button("Reject", use_container_width=True):
        act(service.reject_proposal, p["id"], ok="Rejected")
        st.rerun()


def harness_tab():
    files = service.harness_files()
    st.caption(f"Harness version **{service.harness_version()}**. Edits take effect on the next story. "
               "Files changed here or by an adopted proposal show as edited; revert returns the repo version.")
    if st.session_state.get("last_pr"):
        st.info(f"Pull request for the last adopted change: {st.session_state.last_pr}")
    paths = [f["path"] for f in files]
    path = st.selectbox("File", paths, format_func=lambda p: p + ("  ✎ edited" if next(f for f in files if f["path"] == p)["edited"] else ""))
    f = next(x for x in files if x["path"] == path)
    content = st.text_area("Content", f["content"], height=380, key=f"h-{path}-{hash(f['content'])}")
    note = st.text_input("Why this change? (kept in the history)")
    c1, c2, _ = st.columns([1, 1, 3])
    if c1.button("Save", type="primary", disabled=content == f["content"]):
        act(service.save_harness_file, path, content, note, ok="Saved")
        st.rerun()
    if c2.button("Revert to repo", disabled=not f["edited"]):
        act(service.revert_harness_file, path, ok="Reverted")
        st.rerun()
    with st.expander("Add a skill file"):
        agent = st.selectbox("Agent", ["editor", "writer", "researcher"], key="sk-agent")
        name = st.text_input("Skill name (lowercase, dashes)", key="sk-name")
        body = st.text_area("SKILL.md", height=150, key="sk-body")
        if st.button("Create skill"):
            act(service.save_harness_file, f"{agent}/skills/{name}/SKILL.md", body, "New skill", ok="Skill added")
            st.rerun()


def lessons_tab():
    ls = service.list_lessons()
    st.caption("Lessons are saved when you adopt a change, and are added to that story type's prompts. Retire one that stops helping.")
    if not ls:
        st.caption("No lessons yet.")
    for d in DOMAINS:
        rows = [x for x in ls if x["domain"] == d]
        if not rows:
            continue
        st.markdown(f"#### {d.title()}")
        for x in rows:
            c1, c2 = st.columns([5, 1])
            c1.markdown(("~~" + x["text"] + "~~" if x["retired"] else x["text"]) + f"  \n_from: {x['source']}_")
            if c2.button("Restore" if x["retired"] else "Retire", key=f"l-{x['id']}"):
                act(service.set_lesson_retired, x["id"], not x["retired"])
                st.rerun()


def trace_tab():
    runs = service.list_runs(limit=40)
    if not runs:
        st.caption("No runs yet.")
        return
    rid = st.selectbox("Run", [r["id"] for r in runs], format_func=lambda i: next(f"{r['topic'][:70]} · {r['state']}" for r in runs if r["id"] == i))
    r = service.get_run(rid)
    st.caption(f"Harness {r['harness_version']} · total {r['seconds']:.1f}s · ${r['cost_usd']:.4f}" + (f" · Opik trace {r['trace_id']}" if r["trace_id"] else ""))
    for s in r["spans"]:
        with st.container(border=True):
            st.markdown(f"**{s['agent'].title()}** · {s['model']} · {s['seconds']:.1f}s · {s['tokens_in']}→{s['tokens_out']} tokens · ${s['cost_usd']:.4f}")
            st.markdown(s["summary"])
            st.caption("Harness files: " + ", ".join(s["harness_files"]))
            for g in s["guardrails"]:
                icon = {"pass": "✅", "warn": "⚠️", "fail": "❌", "blocked": "⛔"}.get(g["status"], "")
                st.markdown(f"{icon} {g['name']}: {g['detail']}")
    if r["decision"]:
        st.markdown(f"**Decision:** {r['decision']['action']} {r['decision'].get('note', '')}")


def evals_tab():
    st.caption("Seven saved stories with fixed sources: five test stories feed the improvement loop, "
               "two hold-out stories are never tuned on and only check for regressions.")
    if st.button("Run evals", type="primary"):
        with st.spinner("Running every saved story…"):
            act(service.run_evals, ok="Evals done. Failed test stories went to the Improve inbox.")
        st.rerun()
    ev = service.latest_eval()
    if not ev:
        return
    t, h = ev["summary"]["test"], ev["summary"]["holdout"]
    c = st.columns(4)
    c[0].metric("Test passing", f"{t['passed']}/{t['n']}")
    c[1].metric("Hold-out passing", f"{h['passed']}/{h['n']}")
    c[2].metric("Risk flag recall", _pct(t["recall"]))
    c[3].metric("Claim sourcing", _pct(t["sourcing"]))
    st.dataframe([{"Story": x["topic"], "Split": x["split"], "Passed": "✅" if x["passed"] else "❌", "Sourcing": x["sourcing_text"],
                   "Layout": x["layout_text"], "Missing flags": ", ".join(x["missing"]) or "—"} for x in ev["results"]],
                 hide_index=True, use_container_width=True)
    st.caption(f"Harness {ev['harness_version']} · {ev['created_at'][:16].replace('T', ' ')} UTC · ${ev['summary']['cost_usd']:.3f}")


# ---------------------------------------------------------------- main

def database_ok() -> bool:
    from content_studio import store

    if st.session_state.get("db_ok"):
        return True
    problem = store.check_database()
    if problem:
        st.title("Content Studio")
        st.error("**Can't connect to the database.** " + problem)
        st.caption("Fix DATABASE_URL in the app's secrets, save, and reboot the app. Remove DATABASE_URL to run on a temporary local database instead.")
        return False
    st.session_state.db_ok = True
    return True


groq_key_box()
if gate() and database_ok():
    nav = st.navigation([st.Page(desk, title="Desk", icon="📰", default=True), st.Page(control_room, title="Control room", icon="🛠️")])
    nav.run()
