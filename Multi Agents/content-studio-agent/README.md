# 📰 Content Studio Agent
### A newsroom-style multi-agent pipeline for city news

> **Research → Write → Edit**, with a human editor making the final call.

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

---

## Fixed Article Layout (draft)

1. Headline
2. Dateline (e.g. BENGALURU, 13 December)
3. Intro: who, what, when, where in 1–2 sentences
4. Body
5. Closing line
6. Sources

---

## Key Design Decisions

- **Fact-checking is merged into the Researcher** for v1, so every claim carries its source from the start.
- **Legal and sensitivity flagging sits with the Editor agent**, not a separate agent.
- **The human holds both editorial chairs:** assignment and final approval.

---

## Roadmap

- [ ] Finalise the fixed article layout and its word limits
- [ ] Define each agent's prompt, inputs and outputs
- [ ] **Magazine skill:** turn an approved article into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories

---

## Files

| File | Purpose |
|---|---|
| [PROJECT.md](PROJECT.md) | Project definition: scope, roles, pipeline and decisions |
