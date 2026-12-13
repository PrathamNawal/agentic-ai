# 📰 Content Studio Agent
### A newsroom-style multi-agent pipeline for city news

> **Research → Write → Edit**, with a human editor making the final call, and an agent owner who keeps improving the agents.

---

## What This Is

A lean multi-agent system that researches, writes and edits **Bangalore city news articles**. Each stage is a separate agent with its own role, the same way a newsroom splits the work between a researcher, a reporter and a sub-editor. A human acts as City Editor at both ends: they assign the story at the start and decide go / rework / kill at the end.

**v1 scope**

- **Section:** City (Bangalore)
- **Format:** Text only, no photos
- **Layout:** One fixed article template for every story
- **Out of scope:** SEO, print, distribution, page design

---

## The Pipeline

```
┌──────────────────────┐
│  HUMAN: City Editor  │  → Picks the story and sets the angle
└──────────────────────┘
           │
           ▼
┌──────────────────────┐
│  RESEARCHER agent    │  → Research brief, every claim tagged with its source
└──────────────────────┘
           │
           ▼
┌──────────────────────┐
│  WRITER agent        │  → Draft in the fixed article layout
└──────────────────────┘
           │
           ▼
┌──────────────────────┐
│  EDITOR agent        │  → Edited article + flags (legal, sensitivity, unverified)
└──────────────────────┘
           │
           ▼
┌──────────────────────┐
│  HUMAN: Editor       │  → Go / rework / kill
└──────────────────────┘
```

**Rework** sends the article back to the relevant agent with the editor's notes.

---

## Roles

| Stage | Role | Responsibility | Owner |
|---|---|---|---|
| 1. Assignment | City Editor | Picks the story and sets the angle | Human |
| 2. Research & fact-check | Researcher | Gathers facts, sources, quotes and background; verifies every claim against a source | Researcher agent |
| 3. Writing | Reporter | Writes the draft in the fixed article layout | Writer agent |
| 4. Editing | Sub-Editor | Checks language, style, length and headline; flags legal or sensitive-content risk | Editor agent |
| 5. Final approval | Editor | Go / rework / kill | Human |
| Ongoing | Agent owner | Watches runs, reviews traces, cost and guardrails, and improves the agents' prompts | Human |

---

## Fixed Article Layout (draft)

1. Headline
2. Dateline (e.g. BENGALURU, 13 December)
3. Intro: who, what, when, where in 1–2 sentences
4. Body
5. Closing line
6. Sources

---

## Building Blocks

| Block | What it is |
|---|---|
| **Run store** | One record per story: state, every agent's output, the harness commit used, and the editor's feedback |
| **Orchestrator** | Reads the run store and runs the next step: Researcher → Writer → Editor |
| **Tools per agent** | Researcher: web search and fetch. Writer: article template. Editor: style guide and legal / sensitivity checklist |
| **Desk** | The editor's interface: assign stories, review drafts with sources and flags, go / rework / kill |
| **Control room** | The agent owner's interface: watch runs live, inspect traces, cost and guardrails, work the improvement inbox, review and edit the harness |
| **Foundation layer** | Tracing, evals, cost and latency, guardrails, harness repo, human feedback |

```
Human (editor) ──► Desk ───────┐
                               ├──► Run store ◄──► Orchestrator ──► Researcher → Writer → Editor
Human (owner) ──► Control room ┘         ▲
                                         └── Foundation layer: traces, evals, cost, guardrails, harness, feedback
```

### Interfaces

| Interface | Built as | For |
|---|---|---|
| **Web app** | Next.js (React, Tailwind) on Vercel Hobby | Desk page for the editor; Control room page for the owner, with Overview, Improve, Harness, Lessons, Run trace and Evals tabs |
| **MCP server** | FastAPI app with the MCP server mounted at `/mcp` | The Desk from Claude, Claude Code or any MCP client |
| **REST API** | The same FastAPI app, under `/api` | Scripts and other tools |
| **Opik** | Opik's own screens | Deep traces, and the editor's decisions as feedback scores |

The pipeline is built once as a core API (`content_studio/service.py`), and each interface is a thin layer on top of it. Rules such as "acknowledge every high flag before approving" are enforced in the core, so no interface can skip them.

### Improvement loop

The harness (prompts, guardrails, tool guidance, skills, reference files and per-story-type lessons) is kept as files in a git repo. The loop is inspired by [Harness²](https://github.com/google-research/harness2). One round improves one failure:

```
Collect failures → Reference run → Propose 2 edits → Probe on the same story → Compose a diff
       ▲                                                                            │
       │                                                                            ▼
Save a lesson ◄── Adopt (pull request) ◄── Check test set and hold-out ◄── Blind select A or B
```

- The improver model proposes. You decide, and it never merges.
- Change one thing per round, and compare on the same fixed test set.
- Keep a hold-out of stories that are never used to write edits.
- With 5–20 stories, trust only clear gaps.
- The loop runs from the Control room's Improve tab. An adopted change goes live in the app at once, and, when a GitHub token is set, also opens a draft pull request against the harness files.

---

## Key Design Decisions

- **Fact-checking is merged into the Researcher** for v1, so every claim carries its source from the start.
- **Legal and sensitivity flagging sits with the Editor agent**, not a separate agent.
- **The human holds both editorial chairs:** assignment and final approval.
- **Core first, interfaces on top:** one core API with three thin layers: the Next.js web app, the MCP server and the REST API.
- **Evals, tracing and cost tracking are in v1**, not added later.
- **The harness lives in a git repo, and the improvement loop follows Harness².** The improver proposes, you adopt.
- **Stack:** Agno agents on Groq models, Supabase Postgres, Opik tracing, Next.js on Vercel, FastAPI + MCP (one Python function on Vercel). Agno may be swapped for LangGraph later; only `content_studio/llm.py` and `agents.py` know about it.

---

## Roadmap

The phase-by-phase plan (Define → Design → Build → Evaluate → Operate → Expand) is in [PROJECT_PLAN.md](PROJECT_PLAN.md).

- [x] Fixed article layout and word limits (`harness/shared/limits.json`)
- [x] Each agent's prompt, inputs and outputs (`harness/`, `content_studio/schemas.py`)
- [x] Run store record and run states
- [x] Core pipeline, orchestrator, guardrails and budgets
- [x] Web app with the Desk and the Control room (all six tabs)
- [x] MCP server and REST API
- [x] Opik tracing and decision feedback; starter evals (5 test stories, 2 hold-out)
- [x] Harness files and the improvement loop, with lessons per story type
- [x] Moved the web app from Streamlit to Next.js on Vercel Hobby (faster loads, real UI)
- [ ] Deploy to Vercel with the Supabase and Opik keys (your step: see below)
- [ ] Check the starter eval stories against real Bangalore sources, then grow the set
- [ ] Two weeks of real use and at least two improvement rounds
- [ ] **Magazine skill:** turn an approved article into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories

---

## Run it

Python 3.12 and Node 20+. From this folder:

```bash
pip install -r requirements-dev.txt
npm install
```

Start the API (terminal 1) and the web app (terminal 2):

```bash
uvicorn server.main:app --port 8000
```

```bash
npm run dev
```

Open `http://localhost:3000`. The web app forwards `/api` and `/mcp` to the API on port 8000.

With no Groq key (add yours with *Add Groq key* in the header, or set `GROQ_API_KEY`) the app runs in **demo mode**: offline stand-in agents work on sample sources, so every flow, including the improvement loop, can be tried for free. Data goes to a local SQLite file. All settings are listed in [.env.example](.env.example).

- REST docs: `http://127.0.0.1:8000/docs`
- MCP (streamable HTTP): `http://127.0.0.1:8000/mcp/`. For an MCP client that launches a command, use `python -m server.mcp_stdio`.
- Add it to Claude Code: `claude mcp add --transport http content-studio http://127.0.0.1:8000/mcp/`

Tests (all in demo mode):

```bash
python -m pytest -q
```

## Deploy the web app (Vercel Hobby)

One Vercel project serves both the Next.js pages and the Python API (`api/index.py` runs the FastAPI app as a single function; `vercel.json` routes `/api`, `/mcp` and `/health` to it and allows up to 300 s per request for the agents).

1. **Supabase.** Create a project. In *Connect*, copy the **Session pooler** connection string. The app creates its tables, with row level security on, the first time it starts; `supabase/schema.sql` is there if you'd rather create them by hand.
2. **Opik.** Copy your API key and workspace name from comet.com/opik.
3. **Vercel.** *Add New → Project*, import `prathamnawal/agentic-ai`:
   - Root Directory: `Multi Agents/content-studio-agent`. If Vercel rejects the folder name with a space, rename the folder to `content-studio-agent` at the repo root and use that.
   - Framework preset: Next.js (auto-detected). Leave the build settings as they are.
   - Environment variables (Production):

```
DATABASE_URL        postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
OPIK_API_KEY        ...
OPIK_WORKSPACE      ...
OPIK_PROJECT_NAME   content-studio
# Optional: ask for a password before the app opens
APP_PASSWORD        ...
# Optional: for scripts and MCP clients (Authorization: Bearer <token>)
CONTENT_STUDIO_API_TOKEN   ...
# Optional: a draft PR for every adopted harness change
GITHUB_TOKEN        ...
GITHUB_REPO         prathamnawal/agentic-ai
```

4. Deploy. The URL looks like `https://<project>.vercel.app`. The MCP endpoint is `https://<project>.vercel.app/mcp/` (set `CONTENT_STUDIO_API_TOKEN` first).

**The Groq key is entered in the app, not in the environment variables.** Each person pastes their own key with *Add Groq key*. It is kept in that browser tab only, sent with their requests and never saved or logged; without one, the app runs in demo mode. Because nobody can spend your credit, `APP_PASSWORD` is optional. Set it if you don't want strangers with the link editing the harness or the stories. If you do set `GROQ_API_KEY`, every visitor uses it, and the app then refuses to run without `APP_PASSWORD`.

**Limits on the Hobby plan.** Hobby is for personal, non-commercial use. A request can run for at most 300 s: a story takes about a minute, an eval run or an improvement round (several agent runs in a row) can take a few minutes, and the app shows an error rather than losing data if it is cut off. Hobby has no always-on server, so the first request after a quiet period takes a few extra seconds.

## Code

```
app/, components/, lib/    Web app (Next.js): Desk at /, Control room at /control
api/index.py               Vercel entry: runs the FastAPI app as one function
server/main.py             FastAPI: REST under /api, MCP at /mcp, sign-in
server/mcp_server.py       MCP tools (thin calls into the core)
vercel.json                Routes and the 300 s limit
content_studio/
  service.py               Core API: every interface calls only this
  orchestrator.py          Researcher → Writer → Editor, guardrails, budgets, spans
  agents.py, llm.py        Agno agents on Groq, structured outputs; demo-mode stand-ins in mock.py
  tools.py                 Web search (DuckDuckGo) and page fetch
  guardrails.py            Injection check, quote-in-source, claim limit, layout, brief-only facts
  state.py                 Run states and the approval rule
  harness.py               Harness files: repo base + adopted edits, versioned by hash
  improve.py               The Harness²-style improvement round
  evals/                   Saved stories with fixed sources, scoring
  tracing.py               Opik traces and decision feedback (REST, no SDK)
  store.py                 SQLAlchemy: SQLite locally, Supabase Postgres in production
harness/                   The agents' prompts, guardrails, guides, checklists, limits and lessons
tests/                     Core rules, pipeline, evals, the loop, REST, sign-in and MCP
```

## Files

| File | Purpose |
|---|---|
| [PROJECT.md](PROJECT.md) | Project definition: scope, roles, pipeline, building blocks, decisions and backlog |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | Phase-wise plan: goals, work, deliverables, exit gates, milestones and risks |
