# Content Studio Agent

A lean, newsroom-style multi-agent pipeline that researches, writes and edits city news articles, with a human editor making the final call.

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

## Decisions

- The fact-checker is merged into the Researcher for v1
- Legal and sensitivity flagging sits with the Editor agent
- The human holds the City Editor role and the final approval

## Backlog

- [ ] Finalise the fixed article layout and its word limits
- [ ] Define each agent's prompt, inputs and outputs
- [ ] **Magazine skill:** once an article gets the go, convert it into a digital magazine page (blocked until the reference design is accessible)
- [ ] Later: a separate City Editor agent to pitch stories
