# Content Studio Agent: Project Plan

A phase-by-phase plan for taking the Content Studio Agent from idea to a pipeline that runs every day and improves over time. It follows the same lifecycle as the Foundation projects (Define → Design → Build → Evaluate → Operate), plus a final phase for v2.

See [PROJECT.md](PROJECT.md) for scope, roles and decisions. This file covers **when and in what order**.

---

## At a glance

| # | Phase | Goal | Main output | Exit gate | Rough time |
|---|---|---|---|---|---|
| 1 | Define | Agree on what "good" means | `AGENT_BRIEF.md` | Success metrics and scope signed off | ~1 hour of your decisions |
| 2 | Design | Freeze the contracts and the review experience before writing code | `DESIGN_DOC.md` | Schemas, review screen, harness v0, improvement loop rules and the Opik decision are fixed | 2–3 hours |
| 3 | Build | One story runs end to end, traced and scored | Code: pipeline, tracing, harness, starter evals, improvement loop, web app, MCP server | A real story goes from assign to approve in the web app, visible in Opik | **Built.** Deploy is your step |
| 4 | Evaluate | Grow the starter evals into the full test set and record a baseline | `EVAL_SCORECARD.md` | Baseline meets the thresholds set in Phase 1 | Half a day to a day, mostly checking the test set |
| 5 | Operate | Use it every day and improve it one failure per round | `OPS_RUNBOOK.md` | 2 weeks of real use, at least 2 improvement rounds | 2 weeks of real use |
| 6 | Expand (v2) | New output formats and more coverage | Magazine skill, City Editor agent | Driven by needs found in Phase 5 | Later |

Times assume the code is written with a coding agent, so writing code is not the slow part. The time goes into three things a coding agent can't do for you: your decisions (Phases 1–2), checking that the test stories and their facts are right (Phase 4), and real use on real stories (Phase 5), which is set by the calendar, not by build speed.

```
Define ─► Design ─► Build ──────────────────► Evaluate ─► Operate ─► Expand (v2)
                    3a skeleton + tracing      ▲            │
                    3b foundation + harness    └── improvement loop ──┘
                      repo + starter evals
                    3c improvement loop,
                      agents tuned one by one
                    3d web app + MCP server
```

## Stack

| Layer | Choice | Note |
|---|---|---|
| Agent framework | **Agno** | May be replaced by LangGraph later. Only `content_studio/llm.py` and `agents.py` depend on it |
| Models | **Groq** | Agents: `llama-3.3-70b-versatile`. Improver: `openai/gpt-oss-120b`. Changeable in secrets |
| Run store | **Supabase** Postgres | SQLite locally. Tables are created on start, with row level security on |
| Observability | **Opik** (cloud) | One trace per story, one span per agent, editor decisions as feedback scores |
| Web app | **Next.js** (React, Tailwind), on Vercel Hobby | Desk and Control room. Replaced Streamlit: slow loads, full-page reruns, limited UI |
| MCP server and REST API | **FastAPI** with the MCP server mounted at `/mcp` | A Python function in the same Vercel project; 300 s per request |

Assumptions made during the build are listed in [PROJECT.md](PROJECT.md#assumptions).

### Where the user experience, tracing and evals are built

| What | Built in | Grows in |
|---|---|---|
| Review experience (what the editor sees for each draft) | Designed in Phase 2 | Built into the Desk page in 3d |
| Desk (editor's screen) | 3d: web app page and MCP server | Phase 6: magazine preview |
| Control room, traces, evals and cost (agent owner's screen) | 3a–3d: web app tabs, plus Opik for deep traces | Grows with Phase 5 needs |
| Control room, Improve, Harness and Lessons | 3c: web app tabs, as in the approved mock | Optional draft pull request per adopted change |
| Harness (all prompts, guardrails, skills, reference files and lessons) | 3b: files in `harness/` | Edits in the app are stored on top of the files, versioned by hash |
| Improvement loop | 3c | Phase 5: runs on real failures |
| Tracing | 3a, from the first agent call | Cost and guardrails added in 3b, editor decisions in 3d |
| Evals | 3b: starter set of about 5 stories with automatic checks | Phase 4: full golden set and hold-out; Phase 5: grows from real feedback |

---

## Phase 1: Define

**Goal:** a short, agreed picture of the problem, the user and how success is measured.

**Work**
- Problem statement: what a human city desk spends time on today, and what this pipeline takes off its plate.
- Users: the editor (assigns and approves) and the agent owner (watches and improves). Both are the same person in v1.
- Success metrics, with draft targets to confirm:
  - **Sourcing:** 100% of factual claims in an approved article link to a source.
  - **First-pass go rate:** at least 60% of stories get "go" without rework.
  - **Flag recall:** the Editor agent flags every planted legal or sensitivity risk in the test set.
  - **Cost:** under an agreed amount per article (set once a model is chosen).
  - **Time:** under 10 minutes from assignment to `awaiting_approval`.
- Scope and non-goals: confirm the v1 scope in PROJECT.md (Bangalore, text only, one layout, no SEO or distribution).

**Deliverable:** `AGENT_BRIEF.md`

**Exit gate:** metrics and targets are written down. Phase 4 measures against them.

---

## Phase 2: Design

**Goal:** fix every contract between the parts, so the build is assembly rather than discovery.

**Work**

| Area | What to decide |
|---|---|
| Article layout | Final sections and word limits for each (headline, dateline, intro, body, closing line, sources) |
| Agent specs | For each of Researcher, Writer and Editor: role prompt v0, input schema, output schema, tools, and failure behaviour |
| Research brief format | How each claim is tagged with its source (URL, title, date fetched, quote) |
| Editor flags | Flag types (legal, sensitivity, unverified claim, style) and severity levels |
| Run record | Fields: id, state, assignment, each agent's output, harness commit, flags, feedback, cost, timestamps |
| State machine | `assigned → researching → drafting → editing → awaiting_approval → approved / reworking / killed`, with the allowed transitions and what rework sends back to which agent |
| Review experience | What the editor sees for each draft: the article, its sources beside each claim, the flags and their severity, and what each agent produced. What a rework note looks like and which agent it goes to. Sketched as a mock of the `get_run` output |
| Desk MCP tools | Inputs and outputs for `assign_story`, `get_run`, `list_runs`, `approve`, `rework`, `kill` |
| Harness layout | The repo's file tree: a system prompt, guardrails, tool guidance and skills per agent, the article template, style guide, risk checklist, and lessons per story type (civic, transport, weather, crime, events). Which files the improver may edit (harness files only) |
| Improvement loop | The inbox sources, the 4 re-runs and 3 improver sessions per round, the blind comparison, the adoption rules (better on the test set, no worse on the hold-out), and what a lesson looks like. The Improve, Harness and Lessons screens as shown in the mock |
| Eval checks | The automatic checks (claim sourcing, layout and word limits, risk flagging) and the pass mark for each |
| Guardrails | Claim-source check, injection check on fetched pages, step limit, budget limit per run |
| Stack | Model and provider, agent framework (or plain SDK calls), run store (SQLite to start), web search tool |
| Opik spike | Confirm it covers tracing, evals, cost and feedback. Choose self-hosted or cloud |

**Deliverable:** `DESIGN_DOC.md`, including a style guide and the legal and sensitivity checklist for the Editor agent.

**Exit gate:** schemas, the state machine and the review experience are frozen, harness v0 files exist, the improvement loop rules are written, and Opik is either confirmed or replaced.

---

## Phase 3: Build

All three agents are wired together first as rough versions, then improved one at a time with the improvement loop. Tracing is on from the first agent call, and a small eval set is in place before any agent is tuned, so every change is scored. Each slice ends in something that runs.

### 3a. Skeleton pipeline, traced
- Run store (SQLite) and the state machine.
- The three agents with prompts v0, each returning its schema. Quality is expected to be rough.
- Orchestrator: reads a run, runs the next step, saves the output, moves the state.
- Rework path: editor notes go back to the right agent.
- Opik tracing from the first call: one trace per run, one span per agent.
- A small CLI to run a story end to end.

**Done when:** a story assigned from the CLI reaches `awaiting_approval` with a draft and flags, and its trace is visible in Opik.

### 3b. Foundation layer and starter evals
- Cost and latency logged per agent and per run.
- Guardrails run on every step, with their results logged.
- Harness repo: every prompt, guardrail, tool guide, skill and reference file as a file, with each run pinned to the commit it used. Rollback is a revert.
- Starter eval set: about 5 Bangalore stories, including at least one with a planted legal or sensitivity risk.
- The automatic eval checks from Phase 2, runnable with one command and logged to Opik.
- Saved inputs for each agent (research briefs, drafts), so an agent can be tested on its own.

**Done when:** one command runs the starter set and reports the scores, cost and guardrail hits for each agent.

### 3c. Improvement loop, used to tune the agents one by one
Build the loop described in PROJECT.md into the Control room's Improve tab, then use it on the starter set:
- Improvement inbox: failed evals and guardrail blocks now, with rework notes and kill reasons added in 3d.
- Reference run, two candidate edits (one general, one for the story type), a re-run of each, and a composed diff.
- Blind comparison of the reference and proposed outputs, with the owner's pick.
- Regression check on the test set and the hold-out. Budget cap of 4 story re-runs and 3 improver sessions per round.
- The owner adopts or rejects. Adopting makes the change live at once and, with a GitHub token, opens a draft pull request with the root cause in its description. The loop never adopts on its own.
- Lessons saved per story type after adoption, read by the agents.

Then run it in pipeline order, because each agent depends on the one before it:
1. **Researcher:** scored on claim sourcing.
2. **Writer:** fed saved, known-good research briefs, and scored on layout, word limits and faithfulness to the brief.
3. **Editor:** fed saved drafts, including ones with planted risks, and scored on flag recall.

Testing each agent on saved inputs means a better score comes from that agent's change, not from different inputs upstream. One change per round.

**Done when:** at least one adopted change per agent, each shown by a better test-set score and a hold-out that did not get worse, and each agent passes its checks on the starter set.

### 3d. Web app and Desk MCP server
- Next.js web app: the Desk page and the Control room page, as in the approved mock.
- MCP server (FastAPI, mounted at `/mcp`) and REST API, on top of the same core.
- `approve` refuses unless the run is in `awaiting_approval` and every high flag is acknowledged. The core enforces this, so every interface gets it.
- Go, rework and kill decisions are logged against the Opik trace. Rework notes and kill reasons also go to the improvement inbox.

**Done when:** the editor can assign, review, rework and approve a story in the web app and through MCP.

**Phase exit gate:** one real Bangalore story goes from assign to approve on the deployed web app, fully traced, and the starter evals pass.

**Status:** built and tested in demo mode (23 automated tests) and reviewed independently; the review's 12 findings are fixed. Needs your keys and the deploy to pass the exit gate.

---

## Phase 4: Evaluate

**Goal:** grow the starter evals from Phase 3 into a full test set and record a baseline, so every later change can be compared against it.

**Work**
- Golden test set: grow the starter set to 15–20 Bangalore stories covering civic, transport, weather, crime and events, including some with planted legal or sensitivity risks.
- Hold-out set: 5 stories that are never used to write harness edits. Every improvement proposal is checked against it.
- Eval checks:
  - Claim sourcing (automatic: every claim has a source, and the source supports it)
  - Layout and word limits (automatic)
  - Risk flagging (automatic against the planted risks)
  - Overall quality (new here: LLM judge plus the editor's own score on a sample)
- Run the baseline, then record scores, cost and latency per agent.

**Deliverable:** `EVAL_SCORECARD.md`

**Exit gate:** the baseline meets the Phase 1 targets, or the gaps are understood and the next fixes are planned.

---

## Phase 5: Operate

**Goal:** use the pipeline for real stories and improve it with a steady loop.

**Work**
- Daily use: assign real stories through the Desk, then approve, rework or kill.
- Improvement rounds, following the loop in PROJECT.md. Each week:
  1. Check the Overview against the Phase 1 targets.
  2. Pick one failure from the improvement inbox. The others wait.
  3. Run the loop, which costs about $2 and 10 minutes. Review the root cause, the diff and the regression check, and pick between the blind outputs.
  4. Adopt or reject. On adoption, a lesson is saved for that story type, and a draft pull request is opened if a GitHub token is set.
  5. Retire any lesson that is no longer true.
- Feedback to test set: add reworked or killed stories to the golden set.
- Edit harness files directly in the Harness tab when you already know the fix, then run the evals.
- Watch cost, latency and guardrail hits on the Overview and Run trace tabs, and in Opik.

**Deliverable:** `OPS_RUNBOOK.md`, covering how to run it, what to watch, how to roll back a harness change (revert the merge), how to retire a lesson and what to do when a source site or the model API fails.

**Exit gate:** 2 weeks of real use and at least 2 completed improvement rounds, with the results logged.

---

## Phase 6: Expand (v2)

Started only when Phase 5 shows the need.

| Item | Why | Dependency |
|---|---|---|
| Magazine skill | Turn an approved article into a digital magazine page | **Blocked** until the reference design is accessible |
| City Editor agent | Pitches stories instead of the human picking every one | Enough approved stories to learn what gets picked |
| More sections or cities | Wider coverage | Evals extended to the new section |

---

## Milestones

| Milestone | Marks the end of |
|---|---|
| M1: Brief and design signed off | Phases 1–2 |
| M2: First traced story end to end from the CLI | Phase 3a |
| M3: Starter evals running, and one adopted change per agent from the improvement loop | Phases 3b–3c |
| M4: First story approved through the Desk, on the deployed web app | Phase 3d |
| M5: Baseline scorecard | Phase 4 |
| M6: Two improvement rounds done | Phase 5 |

---

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Hallucinated or unsourced claims | Wrong facts reach the editor | Claim-source guardrail, sourcing eval, human approval gate |
| Weak or paywalled local sources | Thin research briefs | Curate a list of trusted Bangalore sources in Phase 2 |
| Prompt injection from fetched pages | The agent follows instructions in a web page | Injection check on fetched content, with tool output treated as data |
| Opik doesn't cover everything | Foundation layer has gaps | Spike in Phase 2 before building on it |
| Small test set | Noisy comparisons between harness versions | Act only on clear gaps, keep a hold-out, grow the set from real feedback |
| Cost creep across three agents | Each article costs too much | Budget guardrail per run, cost tracked per agent |
| The improver overfits to the test set | A change looks better but only fits the failures it saw | Hold-out never used to write edits, adopt only clear gaps, one change per round |
| The improver proposes a bad edit | The harness gets worse | Edits are validated, retried once, then dropped. Every change shows its diff, and the owner adopts it. Rollback is a revert per file in the Harness tab |
| Improvement rounds cost too much | About $2 and 10 minutes each | Budget cap per round, one failure per round, run only on chosen failures |

---

## Decisions made

- Agent framework: Agno now, LangGraph possibly later
- Models: Groq; one model for the three agents, a larger one for the improver
- Hosting: Vercel Hobby for the web app, REST API and MCP server
- Run store: Supabase Postgres
- Observability: Opik cloud
- Harness: in this repo under `harness/`. Adopted changes go live in the app at once, with an optional draft pull request

## Open decisions

- Final targets for the cost and go-rate metrics (set after the Phase 4 baseline)
- A paid search provider for the Researcher, if DuckDuckGo results are too thin for local news
- Where to host the MCP server once it should be reachable from outside your machine
