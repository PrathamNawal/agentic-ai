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
| Ongoing | Agent owner | Watches runs, reviews traces, cost and guardrails, and improves the agents' harnesses | Human |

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
- The **run store** keeps one record per story: its state, every agent's output, the harness version used, and the editor's feedback.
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
| **Control room** | Agent owner: watch a run live, inspect traces, cost, latency and guardrail hits, review harness changes, compare versions | Opik's own screens | Tab in the same web app |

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
| Harness registry | Versioned bundles of prompts, guardrails, memory, tool guidance and scripts, pinned per agent, with rollback |
| Human feedback | Go / rework / kill decisions logged against each trace |

Opik (open-source LLM observability and evals) is the proposed stack for tracing, evals, cost, version comparison and feedback. This is an assumption to verify against its docs before relying on it. Guardrails are our own code checks, with their results logged to Opik.

### Improvement loop

Modelled on [Harness²](https://github.com/google-research/harness2) (Google Research, Apache 2.0). A **harness** is everything around the model that makes it an agent. Improving an agent therefore means improving its harness, not only its prompt.

**Harness components we can change**

| Component | In Content Studio |
|---|---|
| System prompt | Each agent's prompt |
| Guardrails | Source-required, injection, step and budget limits |
| Memory | Editor lessons, style notes, past stories and corrections |
| Tool guidance | How the Researcher searches, fetches and trims pages |
| Subagents | Splitting an agent, for example a separate fact-checker later |
| Skills | A Bangalore news-style skill |
| Scripts | Word-count, layout and claim-to-source checkers |
| Plugins | Middleware such as the budget limiter and retry logic |

**The loop**

1. **Run and collect failures.** Failed evals, rework notes, kill reasons and guardrail hits.
2. **Diagnose the root cause.** An improver LLM reads the traces of failed runs and names which component is at fault.
3. **Propose harness edits.** One or more edits to the named components, saved as a candidate harness version.
4. **Probe.** Run the candidate against the current harness on the failed stories plus the regression set, comparing quality, cost and latency. The hold-out set is never used here.
5. **Adopt or reject.** The agent owner decides. Nothing is adopted automatically in v1.
6. **Remember.** Save the adopted harness with evidence-backed lessons, so the next diagnosis starts from them.

**Rules:** compare on a fixed test set; keep a hold-out of stories that are never tuned against; with 10–20 stories, trust only clear gaps; the improver needs evidence from traces for every edit it proposes.

**Zero-cost limit:** each round multiplies Groq calls, so a round covers a few failed stories and one candidate at a time.

**What we learned from running the Harness² demo** (`harness2-demo`, deterministic editors, no model credentials)
- A harness is a folder of plain files: `systemprompt.md`, `guardrails.md`, `LongTermMEMORY.md`, `tool_descriptions/tool_guidance.md`, `scripts/`, `skills/`, `sub_agents/` and `plugin/`.
- Each task generated general candidates (`inv`), domain-specific ones (`dom`) and composed ones (`c`), all run on the same task.
- The base harness had a script bug: it summed only positive ledger amounts. The adopted harness removed the filter, and the observed total then matched the source.
- The result was saved as a library entry with the harness, a cue for when to use it, the evidence, and a confidence level.
- The demo used scripted editors, so it shows the mechanics, not how well an LLM would diagnose. A real run needs a model for each role.
- Running Harness² directly would need custom adapters and costs far more per task. It targets coding-agent executors (OpenCode, Codex) and defaults to Vertex models. We copy the design now and revisit direct use later.

## Decisions

- The fact-checker is merged into the Researcher for v1
- Legal and sensitivity flagging sits with the Editor agent
- The human holds the City Editor role and the final approval
- Build the pipeline core first; interfaces are thin layers on top of it
- Phase 1 uses an MCP server for the Desk and Opik's own screens for the Control room; a web app comes in phase 2, when the magazine skill needs a visual review screen
- Evaluation, tracing, cost tracking, harness versions and feedback are part of v1, not added later
- The improvement loop changes the whole harness, not just prompts, following the Harness² design; the improver proposes and the agent owner adopts
- Zero-cost setup: Groq (free tier) as the LLM provider, with the key supplied through an environment variable at the end
- Opik is the proposed observability and evals stack, pending verification

## Backlog

- [ ] Finalise the fixed article layout and its word limits
- [ ] Define each agent's prompt, inputs and outputs
- [ ] Define the run store record and the run states
- [ ] Build the core pipeline and orchestrator
- [ ] Build the Desk MCP server (`assign_story`, `get_run`, `list_runs`, `approve`, `rework`, `kill`)
- [ ] Verify Opik covers tracing, evals, version comparison and feedback; set up self-hosted or cloud
- [ ] Build the golden test set of Bangalore stories, plus a hold-out
- [ ] Define the eval checks: claim sourcing, layout, risk flagging
- [ ] Define the guardrails and their limits
- [ ] Harness registry with version pinning per agent
- [ ] Feedback-to-test-set step: add a reworked or killed story to the test set
- [ ] Improver agent: root-cause diagnosis and harness edit proposals, with evidence
- [ ] Probe runner: candidate against current on the same stories
- [ ] Lessons store: adopted harnesses with cue, evidence and confidence
- [ ] Later: evaluate running Harness² itself (custom benchmark adapter and a Groq-backed executor)
- [ ] Phase 2: web app with Desk and Control room tabs
- [ ] **Magazine skill:** once an article gets the go, convert it into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories
