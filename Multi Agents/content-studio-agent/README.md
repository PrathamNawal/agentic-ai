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
| **Run store** | One record per story: state, every agent's output, the prompt versions used, and the editor's feedback |
| **Orchestrator** | Reads the run store and runs the next step: Researcher → Writer → Editor |
| **Tools per agent** | Researcher: web search and fetch. Writer: article template. Editor: style guide and legal / sensitivity checklist |
| **Desk** | The editor's interface: assign stories, review drafts with sources and flags, go / rework / kill |
| **Control room** | The agent owner's interface: watch runs live, inspect traces, cost and guardrails, edit prompts, compare versions |
| **Foundation layer** | Tracing, evals, cost and latency, guardrails, prompt registry, human feedback |

```
Human (editor) ──► Desk ───────┐
                               ├──► Run store ◄──► Orchestrator ──► Researcher → Writer → Editor
Human (owner) ──► Control room ┘         ▲
                                         └── Foundation layer: traces, evals, cost, guardrails, prompts, feedback
```

### Interfaces by version

| | v1 | v2 |
|---|---|---|
| **Desk** | MCP server, used from Claude, Claude Code or Gemini CLI | Tab in a web app, with the magazine preview |
| **Control room** | Opik's own screens | Tab in the same web app |

The pipeline is built once as a core, and each interface is a thin layer on top of it.

### Improvement loop

How the agents get better over time:

```
Run stories → Collect feedback → Change one prompt → Compare on test set → Promote or roll back
     ▲                                                                              │
     └──────────────────────────────── next round ─────────────────────────────────┘
```

- Change one prompt per round and compare on the same fixed test set.
- Keep a hold-out of stories that are never tuned against.
- With 10–20 stories, trust only clear gaps.

---

## Key Design Decisions

- **Fact-checking is merged into the Researcher** for v1, so every claim carries its source from the start.
- **Legal and sensitivity flagging sits with the Editor agent**, not a separate agent.
- **The human holds both editorial chairs:** assignment and final approval.
- **Core first, interfaces on top:** an MCP server for the Desk and Opik's screens for the Control room in v1, then one web app in v2.
- **Evals, tracing and cost tracking are in v1**, not added later.
- **Opik is the proposed observability stack**, pending verification of what it covers.

---

## Roadmap

The phase-by-phase plan (Define → Design → Build → Evaluate → Operate → Expand) is in [PROJECT_PLAN.md](PROJECT_PLAN.md).

- [ ] Finalise the fixed article layout and its word limits
- [ ] Define each agent's prompt, inputs and outputs
- [ ] Define the run store record and run states
- [ ] Build the core pipeline, orchestrator and Desk MCP server
- [ ] Set up Opik; build the golden test set and eval checks
- [ ] Prompt registry with version pinning, and the feedback-to-test-set step
- [ ] v2: web app with Desk and Control room tabs
- [ ] **Magazine skill:** turn an approved article into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories

---

## Files

| File | Purpose |
|---|---|
| [PROJECT.md](PROJECT.md) | Project definition: scope, roles, pipeline, building blocks, decisions and backlog |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | Phase-wise plan: goals, work, deliverables, exit gates, milestones and risks |
