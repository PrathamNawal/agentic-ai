# Content Studio Agent

A lean, newsroom-style multi-agent pipeline that researches, writes and edits city news articles, with a human editor making the final call. A second human, the agent owner, watches the pipeline and improves the agents over time.

## Scope (v1)

- **Section:** City — Bangalore
- **Format:** Text only, no photos
- **Layout:** One fixed article template for every story
- **Out of scope:** SEO, print, distribution, page design

## Roles

| Stage | Role | Responsibility | Owner |
|---|---|---|---|
| 1. Assignment | City Editor | Picks the story and sets the angle | Human |
| 2. Research & fact-check | Researcher | Gathers facts, sources, quotes and background; verifies every claim against a source | Researcher agent |
| 3. Writing | Reporter | Writes the draft in the fixed article layout | Writer agent |
| 4. Editing | Sub-Editor | Checks language, style, length and headline; flags legal or sensitive-content risk | Editor agent |
| 5. Final approval | Editor | Go / rework / kill | Human |
| Ongoing | Agent owner | Watches runs, reviews traces, cost and guardrails, and improves the agents' prompts | Human |

The City Editor and the Editor are the same person in v1. The agent owner is the same person too, wearing a different hat.

## Pipeline

```
Human (assign) → Researcher → Writer → Editor → Human (go / rework / kill)
```

- **Researcher → Writer:** a research brief in which every claim is tagged with its source
- **Writer → Editor:** a draft in the fixed article layout
- **Editor → Human:** an edited article plus any flags (legal, sensitivity, unverified claims)
- **Rework** sends the article back to the relevant agent with the editor's notes

## Fixed article layout (draft)

1. Headline
2. Dateline (e.g. BENGALURU, 13 December)
3. Intro: who, what, when, where in 1–2 sentences
4. Body
5. Closing line
6. Sources

## Building blocks

### Orchestrator and run store

- Each story is a **run** with a state: `assigned → researching → drafting → editing → awaiting_approval → approved / reworking / killed`.
- The **run store** keeps one record per story: its state, every agent's output, the harness commit used, and the editor's feedback.
- The **orchestrator** reads the run store and runs the next step of the pipeline.
- The pipeline is built once as a core. Interfaces are thin layers on top, so a new interface never means rebuilding the pipeline.

### Tools and data per agent

| Agent | Uses |
|---|---|
| Researcher | Web search and page fetch |
| Writer | The article template with its word limits |
| Editor | A style guide and a legal and sensitivity checklist |

### Interfaces

| Interface | For | v1 | v2 |
|---|---|---|---|
| **Desk** | Editor: assign stories, review drafts with their sources and flags, go / rework / kill, later the magazine preview | MCP server, used from Claude, Claude Code or Gemini CLI | Tab in a web app |
| **Control room** | Agent owner: watch runs, inspect traces, cost, latency and guardrail hits; work the improvement inbox, review proposed harness changes, edit harness files, manage lessons | Opik's screens for traces, evals and cost. The improvement loop runs as a command, with GitHub pull requests as the review screen | Tabs in the same web app: Overview, Improve, Harness, Lessons, Run trace, Evals |

- The MCP tools for the Desk: `assign_story`, `get_run`, `list_runs`, `approve`, `rework` (with notes), `kill`.
- `approve` only works when a run is in `awaiting_approval`, with its flags shown, so a stray "looks good" cannot publish an article with unresolved flags.

### Foundation layer

Every agent call runs through this layer.

| Block | What it does |
|---|---|
| Tracing | One trace per story, one span per agent |
| Evals | A golden set of Bangalore stories, with checks for claim sourcing, layout and risk flagging |
| Cost and latency | Tokens, cost and time per article and per agent |
| Guardrails | A source required for every claim, injection checks, step and budget limits |
| Harness repo | Every harness file is versioned in git. Each run records the commit it used. Rollback is a revert |
| Human feedback | Go / rework / kill decisions logged against each trace, and sent to the improvement inbox |

Opik (open-source LLM observability and evals) is the proposed stack for tracing, evals, cost and feedback. This is an assumption to verify against its docs before relying on it. Guardrails are our own code checks, with their results logged to Opik.

### The harness

The harness is everything around the model. It is kept as files in a git repo, so every change has a diff, a review and a rollback.

| Component | Files | Used by |
|---|---|---|
| System prompt | One per agent | Researcher, Writer, Editor |
| Guardrails | Step, budget and source rules | Researcher, Editor |
| Tool guidance | How to search and fetch, which sources to prefer | Researcher |
| Skills | Short how-to files for a story type, such as verifying civic claims | Any agent |
| Reference files | Article template, style guide, legal and sensitivity checklist | Writer, Editor |
| Memory | Lessons per story type: civic, transport, weather, crime, events | Any agent |

Sub-agents, scripts and plugins are not used in v1.

### Improvement loop

Inspired by [Harness²](https://github.com/google-research/harness2) (Google Research), which improves an agent's harness by proposing edits, testing them on the same task and composing a better harness from what the runs show. We borrow the design and build our own small version. Harness² improves without ground truth. We also have the editor's decisions and the evals, so we use both.

One round improves one failure:

1. **Collect.** The improvement inbox gathers rework notes, kill reasons, failed evals and guardrail blocks, each linked to its trace.
2. **Reference run.** Re-run the failed story on the current harness.
3. **Propose.** An improver model writes two candidate edits: one general, which should help any story, and one specific to the story type. Each edit contains only the files it changes.
4. **Probe.** Re-run the same story with each candidate and compare it with the reference run. This gives the root cause: which agent, which file, and why.
5. **Compose.** Combine the candidates into one proposed change, shown as a file diff. An invalid edit is retried once, then dropped.
6. **Select.** A blind comparison of the reference output and the proposed output. The improver model picks one, and so does the owner, before seeing which is which.
7. **Check.** Score the proposal on the test set and the hold-out. It must be better on the test set and no worse on the hold-out.
8. **Adopt.** The owner opens a pull request and merges it. Rejecting changes nothing.
9. **Reflect.** After adoption, a lesson is saved for that story type. Later stories of that type read it first. The owner can retire a lesson.

Budget per round: 4 story re-runs and 3 improver sessions. This follows Harness²'s budget at its smallest setting. Our estimate is about $2 and 10 minutes. Per-story improvement (running the loop on every story) is out of scope for v1 because it would multiply the cost of each article by about 5.

Rules:
- One failure and one change per round. Other failures wait.
- Always score on the same fixed test set.
- The hold-out is never used to write edits.
- With 5–20 stories, trust only clear gaps.
- The improver model edits harness files only, never code or the model, and never merges. The owner decides.

## Decisions

- The fact-checker is merged into the Researcher for v1
- Legal and sensitivity flagging sits with the Editor agent
- The human holds the City Editor role and the final approval
- Build the pipeline core first; interfaces are thin layers on top of it
- v1 uses an MCP server for the Desk and Opik's own screens for the Control room; a web app comes in v2, when the magazine skill needs a visual review screen
- Evaluation, tracing, cost tracking, the harness repo and feedback are part of v1, not added later
- The harness is kept as files in a git repo. Every change is a pull request, and the improver model never merges
- The improvement loop follows Harness²: propose, probe, compose, blind select, then save a lesson. It improves one failure per round
- In v1 the improvement loop runs as a command with GitHub pull requests as the review screen. The Improve, Harness and Lessons tabs come in v2
- Opik is the proposed observability and evals stack, pending verification

## Backlog

- [ ] Finalise the fixed article layout and its word limits
- [ ] Define each agent's prompt, inputs and outputs
- [ ] Define the run store record and the run states
- [ ] Build the core pipeline and orchestrator
- [ ] Build the Desk MCP server (`assign_story`, `get_run`, `list_runs`, `approve`, `rework`, `kill`)
- [ ] Verify Opik covers tracing, evals, cost and feedback; set up self-hosted or cloud
- [ ] Build the golden test set of Bangalore stories, plus a hold-out
- [ ] Define the eval checks: claim sourcing, layout, risk flagging
- [ ] Define the guardrails and their limits
- [ ] Harness repo: file layout, run-to-commit pinning, rollback by revert
- [ ] Improvement inbox: collect rework notes, kill reasons, failed evals and guardrail blocks
- [ ] Improvement loop command: reference run, propose, probe, compose, blind select, check, pull request
- [ ] Lessons per story type, read by the agents, with retire
- [ ] Feedback-to-test-set step: add a reworked or killed story to the test set
- [ ] v2: web app with Desk and Control room tabs (Overview, Improve, Harness, Lessons, Run trace, Evals)
- [ ] **Magazine skill:** once an article gets the go, convert it into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories
