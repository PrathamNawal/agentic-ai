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

| Interface | For | v1 |
|---|---|---|
| **Desk** | Editor: assign stories, review drafts with their sources and flags, go / rework / kill, later the magazine preview | Desk page of the web app, and the MCP server for Claude, Claude Code or any MCP client |
| **Control room** | Agent owner: watch runs, inspect traces, cost, latency and guardrail hits; work the improvement inbox, review proposed harness changes, edit harness files, manage lessons | Control room page of the web app: Overview, Improve, Harness, Lessons, Run trace, Evals. Opik for deep traces |

- All interfaces call one core API, `content_studio/service.py`. The web app, the REST API and the MCP server hold no rules of their own.
- The MCP tools: `assign_story`, `list_stories`, `get_story`, `acknowledge_flag`, `approve_story`, `rework_story`, `kill_story`, `list_failures`, `overview`.
- `approve` only works when a run is in `awaiting_approval` and every high-severity flag has been acknowledged, so a stray "looks good" cannot publish an article with unresolved flags.
- At most 3 reworks per story; then the editor approves or kills it.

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
8. **Adopt.** The owner adopts the change, which goes live at once; with a GitHub token a draft pull request is also opened. Adoption needs the owner's blind pick to be the proposed output, and a hold-out that got no worse. Rejecting changes nothing.
9. **Reflect.** After adoption, a lesson is saved for that story type. Later stories of that type read it first. The owner can retire a lesson.

Budget per round: 4 story re-runs and 3 improver steps (two candidates and a compose, each retried once at most, plus the blind pick: at most 7 calls), and $3. This follows Harness²'s budget at its smallest setting. Our estimate is about $2 and 10 minutes. Per-story improvement (running the loop on every story) is out of scope for v1 because it would multiply the cost of each article by about 5.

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
- v1 has a Next.js web app on Vercel (Desk and Control room), an MCP server and a REST API, all thin layers over one core API. The MCP server and REST API are one FastAPI app
- Evaluation, tracing, cost tracking, the harness repo and feedback are part of v1, not added later
- The harness is kept as files in a git repo. Changes made in the app (by hand, or adopted from the loop) are stored in the database on top of the repo files and take effect at once; with a GitHub token, each adopted change also opens a draft pull request. The improver model never adopts or merges
- The improvement loop follows Harness²: propose, probe, compose, blind select, then save a lesson. It improves one failure per round
- The improvement loop runs from the Improve tab of the Control room. The owner also sees the two outputs blind, and can adopt only if they picked the proposed one; a change that makes the hold-out worse cannot be adopted
- Stack: **Agno** as the agent framework (LangGraph may replace it later), **Groq** for models, **Supabase** Postgres for the run store, **Opik** for tracing, **Next.js on Vercel Hobby** for the web app, **FastAPI** (a Python function on the same Vercel project) for the REST API and MCP server

## Assumptions

Made during the build, so that you only had to decide the big things. Change any of them by telling me.

| Assumption | Why | Where to change it |
|---|---|---|
| Agents use `llama-3.3-70b-versatile`; the improver uses `openai/gpt-oss-120b` | Good structured output on Groq at low cost | `AGENT_MODEL`, `IMPROVER_MODEL` secrets |
| If Groq retires a model, or the key can't use it, the app asks Groq which models the key can use and switches to the best chat model (gpt-oss-120b, llama-3.3-70b, llama-4, qwen3, in that order), remembering the choice until the app restarts | Groq changes its model list often, and a story shouldn't fail for it | `MODEL_PREFERENCE` in `content_studio/llm.py`; pin a model with `AGENT_MODEL` |
| Groq prices in the code are estimates | Used only for the cost budget and dashboards | `PRICES` in `content_studio/config.py` |
| Budget: $0.50 per pipeline pass, $1.50 per story across reworks, $3 per improvement round; at most 6 pages, 20 claims. A model missing from the price table is charged at $1 / $3 per million tokens, so the budgets still hold | Keeps a runaway run cheap | `content_studio/config.py` |
| Web search is DuckDuckGo (no key), region India; social media pages are skipped | Free and keyless for v1. Editor-supplied links are fetched first | `content_studio/tools.py` |
| The web app, REST API and MCP server are one Vercel project | One deploy, one URL, one database. Moved from Streamlit after slow loads and a poor UI | `vercel.json`, `api/index.py` |
| Agent steps run inside a request (max 300 s); the browser polls for progress | Serverless can't run work after the response. A story takes about a minute; evals and improvement rounds can take several | `server/main.py`; parallel evals in `content_studio/evals` |
| Opik is called over its REST API, not its SDK | The SDK pushes the Python bundle past Vercel's size limit | `content_studio/tracing.py` |
| Only local host names and this project's Vercel host names are accepted | Protects against DNS-rebinding attacks | `CONTENT_STUDIO_ALLOWED_HOSTS` for a custom domain |
| Demo mode when there is no `GROQ_API_KEY` | Every flow can be tried and tested without spending credit | `CONTENT_STUDIO_MOCK` |
| The starter eval stories use invented sources | They test the agents' behaviour, not facts. Replace them with checked real stories in Phase 4 | `content_studio/evals/stories.json` |
| One open improvement proposal at a time | One change per round, as in Harness² | `service.run_improvement` |
| Each person enters their own Groq key in the web app; it lives only in their browser session | Your credit can't be spent by anyone with the link, and no key sits in the project's environment variables | Header of the web app (Add Groq key) |
| The app password is optional with session keys, and required if a Groq key is put in the secrets | With a shared server key, the link alone would spend your credit | `APP_PASSWORD` |
| Without a password, anyone with the link can see stories and edit the shared harness | Acceptable while the link is private; set `APP_PASSWORD` before sharing it | `APP_PASSWORD` |
| Source links are fetched only from public addresses, with each redirect re-checked and at most 2 MB read | Stops a link from reaching internal services | `content_studio/tools.py` |
| The REST API answers only to `localhost` and `127.0.0.1` | Stops a web page from reaching it through DNS rebinding. Set `CONTENT_STUDIO_ALLOWED_HOSTS` and a token to host it | `server/main.py` |
| Only the owner may change `shared/limits.json`; the improver may not | The evals score layout against these limits, so the improver could otherwise pass by moving them | `content_studio/harness.py` |
| A change is adopted only if the test set got better, nothing got worse, and the harness has not changed since the round ran | Stops a stale proposal from undoing a later edit | `service.adopt_proposal` |

## Backlog

- [x] Fixed article layout and its word limits
- [x] Each agent's prompt, inputs and outputs
- [x] Run store record and run states
- [x] Core pipeline and orchestrator
- [x] MCP server and REST API (FastAPI)
- [x] Opik tracing, with editor decisions as feedback scores (cloud)
- [x] Starter test set of 5 stories plus a hold-out of 2
- [x] Eval checks: claim sourcing, layout, risk flagging
- [x] Guardrails and their limits
- [x] Harness files: layout, run-to-version pinning (hash), revert per file
- [x] Improvement inbox: rework notes, kill reasons, failed evals and guardrail blocks
- [x] Improvement loop: reference run, propose, probe, compose, blind select, check, adopt (with optional pull request)
- [x] Lessons per story type, read by the agents, with retire
- [x] Web app with Desk and Control room (Overview, Improve, Harness, Lessons, Run trace, Evals)
- [ ] Deploy to Vercel Hobby with the Supabase and Opik keys
- [ ] Replace the starter stories with checked real Bangalore stories; grow to 15–20
- [ ] Feedback-to-test-set step: add a reworked or killed story to the test set
- [ ] **Magazine skill:** once an article gets the go, convert it into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories
