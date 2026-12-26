# Decisions log

Made by the engineering lead to keep the launch moving. Each one can be reversed; the "Revisit" column says when it is worth a second look.

| ID | Date | Decision | Why | Revisit |
|---|---|---|---|---|
| D-1 | 26 Dec | Launch on **Render** (free web service, one Docker container) instead of Vercel Hobby | The Vercel token supplied earlier was rejected ("invalid token") and the Vercel connector is read-only. The Render connector is connected, so the lead can deploy and debug end to end | When the owner supplies a working Vercel token. `vercel.json` and `api/index.py` are kept, so Vercel still works |
| D-2 | 26 Dec | One container serves both the API and the web app (Next.js exported to static files, served by FastAPI) | One service, one URL, no cross-origin setup, cookies just work. Render has no 300 s request cap | If the UI needs server rendering |
| D-3 | 26 Dec | Free plan, Oregon region | No cost. Idle sleep of about a minute on first visit is acceptable for a first launch | If it is used daily: Starter (about $7/month) keeps it awake; Singapore is closer to India |
| D-4 | 26 Dec | Deploy from the branch `claude/practical-goldberg-jws8ek`, not `main` | The pull request is still a draft awaiting the owner's review; no merge without them | After the PR is merged: point the service at `main` |
| D-5 | 26 Dec | Created a dedicated database role `cs_app` (generated password, kept only in Render's env vars) with a policy on each `cs_*` table, instead of using the `postgres` role | Supabase doesn't let SQL change the `postgres` password, and the owner's old password was in the retired Streamlit secrets. The `anon` and `authenticated` roles stay locked out | Rotate in Supabase (`ALTER ROLE cs_app PASSWORD ...`) and update `DATABASE_URL` in Render |
| D-6 | 26 Dec | No `APP_PASSWORD`; the app opens without sign-in | There is no server Groq key, so strangers cannot spend credit. Each person brings their own Groq key. Stranger risk: editing the harness or stories | Set `APP_PASSWORD` in Render before sharing the link widely |
| D-7 | 26 Dec | Opik tracing off at launch | The Opik key is a secret the lead cannot pass along without seeing it; tracing is optional | Add `OPIK_API_KEY`, `OPIK_WORKSPACE`, `OPIK_PROJECT_NAME` in Render |
| D-8 | 26 Dec | Launch in demo mode until a Groq key is entered in the app | The owner asked to add the Groq key themselves at the end | Immediately after launch |
| D-9 | 26 Dec | Restore the paused Supabase project instead of creating a new one | Keeps the tables already created | Free projects pause after about a week idle; any weekly use avoids it |
