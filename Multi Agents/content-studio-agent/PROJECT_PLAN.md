# Content Studio Agent: Project Plan

A phase-by-phase plan for taking the Content Studio Agent from idea to a pipeline that runs every day and improves over time. It follows the same lifecycle as the Foundation projects (Define → Design → Build → Evaluate → Operate), plus a final phase for v2.

See [PROJECT.md](PROJECT.md) for scope, roles and decisions. This file covers **when and in what order**.

---

## At a glance

| # | Phase | Goal | Main output | Exit gate | Rough time |
|---|---|---|---|---|---|
| 1 | Define | Agree on what "good" means | `AGENT_BRIEF.md` | Success metrics and scope signed off | ~1 hour of your decisions |
| 2 | Design | Freeze the contracts before writing code | `DESIGN_DOC.md` | Schemas, prompts v0 and the Opik decision are fixed | 2–3 hours |
| 3 | Build | One story runs end to end, traced | Code: pipeline, foundation layer, Desk MCP | A real story goes from `assign_story` to `approve`, visible in Opik | A few hours with a coding agent |
| 4 | Evaluate | Measure a baseline on a fixed test set | `EVAL_SCORECARD.md` | Baseline meets the thresholds set in Phase 1 | Half a day to a day, mostly checking the test set |
| 5 | Operate | Use it every day and improve it in rounds | `OPS_RUNBOOK.md` | 2 weeks of real use, at least 2 improvement rounds | 2 weeks of real use |
| 6 | Expand (v2) | Better interfaces and new output formats | Web app, magazine skill | Driven by needs found in Phase 5 | Later |

Times assume the code is written with a coding agent, so writing code is not the slow part. The time goes into three things a coding agent can't do for you: your decisions (Phases 1–2), checking that the test stories and their facts are right (Phase 4), and real use on real stories (Phase 5), which is set by the calendar, not by build speed.

```
Define ─► Design ─► Build ─────────────► Evaluate ─► Operate ─► Expand (v2)
                    3a core               ▲            │
                    3b foundation         └── improvement loop ──┘
                    3c Desk MCP
```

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
| Run record | Fields: id, state, assignment, each agent's output, prompt versions, flags, feedback, cost, timestamps |
| State machine | `assigned → researching → drafting → editing → awaiting_approval → approved / reworking / killed`, with the allowed transitions and what rework sends back to which agent |
| Desk MCP tools | Inputs and outputs for `assign_story`, `get_run`, `list_runs`, `approve`, `rework`, `kill` |
| Guardrails | Claim-source check, injection check on fetched pages, step limit, budget limit per run |
| Stack | Model and provider, agent framework (or plain SDK calls), run store (SQLite to start), web search tool |
| Opik spike | Confirm it covers tracing, evals, prompt versions, cost and feedback. Choose self-hosted or cloud |

**Deliverable:** `DESIGN_DOC.md`, including a style guide and the legal and sensitivity checklist for the Editor agent.

**Exit gate:** schemas and the state machine are frozen, prompts v0 exist, and Opik is either confirmed or replaced.

---

## Phase 3: Build

Built in three slices. Each one ends in something that runs.

### 3a. Core pipeline
- Run store (SQLite) and the state machine.
- The three agents, each called with its prompt and returning its schema.
- Orchestrator: reads a run, runs the next step, saves the output, moves the state.
- Rework path: editor notes go back to the right agent.
- A small CLI to run a story end to end.

**Done when:** a story assigned from the CLI reaches `awaiting_approval` with a sourced draft and flags.

### 3b. Foundation layer
- Tracing: one trace per run, one span per agent, in Opik.
- Cost and latency logged per agent and per run.
- Guardrails run on every step, with their results logged.
- Prompt registry: versioned prompts per agent, each run pinned to the versions it used.
- Human decisions (go, rework, kill) logged against the trace.

**Done when:** every run shows up in Opik with spans, cost, guardrail results and the editor's decision.

### 3c. Desk MCP server
- The six Desk tools, on top of the same core.
- `approve` refuses unless the run is in `awaiting_approval`, and it shows any open flags first.
- Tested from Claude Code and one other client.

**Done when:** the editor can assign, review, rework and approve a story without touching the CLI.

**Phase exit gate:** one real Bangalore story goes from `assign_story` to `approve` through the MCP server, fully traced.

---

## Phase 4: Evaluate

**Goal:** a baseline score on a fixed test set, so every later change can be compared against it.

**Work**
- Golden test set: 15–20 Bangalore stories covering civic, transport, weather, crime and events, including some with planted legal or sensitivity risks.
- Hold-out set: 5 stories that are never used for tuning.
- Eval checks:
  - Claim sourcing (automatic: every claim has a source, and the source supports it)
  - Layout and word limits (automatic)
  - Risk flagging (automatic against the planted risks)
  - Overall quality (LLM judge plus the editor's own score on a sample)
- Run the baseline, then record scores, cost and latency per agent.

**Deliverable:** `EVAL_SCORECARD.md`

**Exit gate:** the baseline meets the Phase 1 targets, or the gaps are understood and the next fixes are planned.

---

## Phase 5: Operate

**Goal:** use the pipeline for real stories and improve it with a steady loop.

**Work**
- Daily use: assign real stories through the Desk, then approve, rework or kill.
- Improvement rounds, following the loop in PROJECT.md:
  1. Review the week's rework notes, kill reasons and guardrail hits.
  2. Change one prompt and save it as a new version.
  3. Compare new against old on the test set.
  4. Promote it or roll it back.
- Feedback to test set: add reworked or killed stories to the golden set.
- Watch cost, latency and guardrail hits in Opik.

**Deliverable:** `OPS_RUNBOOK.md`, covering how to run it, what to watch, how to roll back a prompt and what to do when a source site or the model API fails.

**Exit gate:** 2 weeks of real use and at least 2 completed improvement rounds, with the results logged.

---

## Phase 6: Expand (v2)

Started only when Phase 5 shows the need.

| Item | Why | Dependency |
|---|---|---|
| Web app with Desk and Control room tabs | Reviewing drafts and traces in one screen, instead of MCP plus Opik | Stable core and run store |
| Magazine skill | Turn an approved article into a digital magazine page | **Blocked** until the reference design is accessible |
| City Editor agent | Pitches stories instead of the human picking every one | Enough approved stories to learn what gets picked |
| More sections or cities | Wider coverage | Evals extended to the new section |

---

## Milestones

| Milestone | Marks the end of |
|---|---|
| M1: Brief and design signed off | Phases 1–2 |
| M2: First story end to end from the CLI | Phase 3a |
| M3: First traced story approved through the Desk | Phase 3 |
| M4: Baseline scorecard | Phase 4 |
| M5: Two improvement rounds done | Phase 5 |

---

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Hallucinated or unsourced claims | Wrong facts reach the editor | Claim-source guardrail, sourcing eval, human approval gate |
| Weak or paywalled local sources | Thin research briefs | Curate a list of trusted Bangalore sources in Phase 2 |
| Prompt injection from fetched pages | The agent follows instructions in a web page | Injection check on fetched content, with tool output treated as data |
| Opik doesn't cover everything | Foundation layer has gaps | Spike in Phase 2 before building on it |
| Small test set | Noisy comparisons between prompt versions | Act only on clear gaps, keep a hold-out, grow the set from real feedback |
| Cost creep across three agents | Each article costs too much | Budget guardrail per run, cost tracked per agent |

---

## Open decisions

- Model and provider for each agent (one model for all three, or a cheaper one for some)
- Agent framework, or plain SDK calls
- Web search provider for the Researcher
- Opik self-hosted or cloud
- Final targets for the cost and go-rate metrics
