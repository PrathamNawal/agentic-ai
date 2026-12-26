# Content Studio: build and launch plan

Owner of this plan: the engineering lead (Claude). The product owner decides direction; the lead makes the rest and records it in [DECISIONS.md](DECISIONS.md) so it can be revisited.

**Goal:** a live link to Content Studio that the product owner can open, assign a story, and decide on it.

## Where it stands (26 Dec 2026)

| Area | State |
|---|---|
| Core API, agents, guardrails, improvement loop, evals | Built, 35 tests pass |
| REST API and MCP server | Built (`server/`) |
| Web app (Next.js: Desk, Control room) | Built and click-tested in demo mode |
| Database (Supabase project `content-studio`, tables, row level security) | Exists; it had paused from inactivity and was restored |
| Hosting | **Live on Render**: https://content-studio-npg5.onrender.com (see D-1) |

## Phases

| # | Phase | Output | Exit check |
|---|---|---|---|
| 1 | Read the project end to end | Findings below | Known risks listed |
| 2 | Make the app deployable on one host | `Dockerfile`; the API serves the exported web app | Local run: `/`, `/control/`, `/health`, `/api/*` all answer |
| 3 | Database | Supabase restored; new password set; connection string held only in the host's env | App's `db_problem` is empty |
| 4 | Deploy | Render web service from this branch | Build passes; `/health` answers |
| 5 | Smoke test on the live URL | Assign a story in demo mode, acknowledge a flag, approve | Story saved in Supabase `cs_runs` |
| 6 | Hand-over | Live link; the owner adds a Groq key in the app header | Real agents run once |
| 7 | After launch | Real-source eval stories, Opik, custom domain, password | Tracked in DECISIONS.md "Revisit" |

## Findings from reading the project

- Streamlit was retired; the same core now sits behind a Next.js UI. Nothing in the core depends on the host.
- The sign-in, per-request Groq key and cost budgets are in place. With no server Groq key the app is safe to run open: nobody can spend the owner's credit.
- Risks: live search can be throttled from cloud hosts (fallbacks exist; pasted source links always work); live Groq and Opik have never run against real keys from this environment; free hosting sleeps when idle.

## Launch checklist

- [x] Code merged with `main` (audit fixes included)
- [x] Supabase active, app role created, tables present
- [x] Render service created and healthy
- [x] Live smoke test passed (story created in demo mode and saved to Supabase)
- [x] Link given to the owner
- [ ] Owner adds a Groq key in the app header (real agents)
