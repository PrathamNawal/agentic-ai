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
- The **run store** keeps one record per story: its state, every agent's output, the prompt versions used, and the editor's feedback.
- The **orchestrator** reads the run store and runs the next step of the pipeline.
- The pipeline is built once as a core. Interfaces are thin layers on top, so a new interface never means rebuilding the pipeline.

### Tools and data per agent

| Agent | Uses |
|---|---|
| Researcher | Web search and page fetch |
| Writer | The article template with its word limits |
| Editor | A style guide and a legal and sensitivity checklist |

### Interfaces

| Interface | For | Phase 1 | Phase 2 |
|---|---|---|---|
| **Desk** | Editor: assign stories, review drafts with their sources and flags, go / rework / kill, later the magazine preview | MCP server, used from Claude, Claude Code or Gemini CLI | Tab in a web app |
| **Control room** | Agent owner: watch a run live, inspect traces, cost, latency and guardrail hits, edit prompts, compare versions | Opik's own screens | Tab in the same web app |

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
| Prompt registry | Versioned prompts per agent, with rollback |
| Human feedback | Go / rework / kill decisions logged against each trace |

Opik (open-source LLM observability and evals) is the proposed stack for tracing, evals, cost, prompt versions and feedback. This is an assumption to verify against its docs before relying on it. Guardrails are our own code checks, with their results logged to Opik.

### Improvement loop

How the agents get better over time:

1. **Run stories.** Each run records the prompt versions it used.
2. **Collect feedback.** Rework notes, kill reasons and guardrail hits.
3. **Change one prompt.** Save it as a new version in the registry.
4. **Compare on the test set.** New against old on quality, cost and latency.
5. **Promote or roll back.** Pin the winning version to the agent, then start the next round.

Rules: change one thing per round; always compare on the same fixed test set; keep a hold-out of stories that are never tuned against; with 10–20 stories, trust only clear gaps.

## Decisions

- The fact-checker is merged into the Researcher for v1
- Legal and sensitivity flagging sits with the Editor agent
- The human holds the City Editor role and the final approval
- Build the pipeline core first; interfaces are thin layers on top of it
- Phase 1 uses an MCP server for the Desk and Opik's own screens for the Control room; a web app comes in phase 2, when the magazine skill needs a visual review screen
- Evaluation, tracing, cost tracking, prompt versions and feedback are part of v1, not added later
- Opik is the proposed observability and evals stack, pending verification

## Backlog

- [ ] Finalise the fixed article layout and its word limits
- [ ] Define each agent's prompt, inputs and outputs
- [ ] Define the run store record and the run states
- [ ] Build the core pipeline and orchestrator
- [ ] Build the Desk MCP server (`assign_story`, `get_run`, `list_runs`, `approve`, `rework`, `kill`)
- [ ] Verify Opik covers tracing, evals, prompt versions and feedback; set up self-hosted or cloud
- [ ] Build the golden test set of Bangalore stories, plus a hold-out
- [ ] Define the eval checks: claim sourcing, layout, risk flagging
- [ ] Define the guardrails and their limits
- [ ] Prompt registry with version pinning per agent
- [ ] Feedback-to-test-set step: add a reworked or killed story to the test set
- [ ] Phase 2: web app with Desk and Control room tabs
- [ ] **Magazine skill:** once an article gets the go, convert it into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories
