"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useStatus } from "@/components/Shell";
import { Btn, Card, ErrorNote, Field, inputCls, Pill, Spinner, useAction, useToast } from "@/components/ui";

const TABS = ["Overview", "Improve", "Harness", "Lessons", "Run trace", "Evals"] as const;
type Tab = (typeof TABS)[number];
const pct = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);

export default function Control() {
  const [tab, setTab] = useState<Tab>("Overview");
  useEffect(() => {
    const t = new URLSearchParams(location.search).get("tab");
    if (t && (TABS as readonly string[]).includes(t)) setTab(t as Tab);
  }, []);
  function go(t: Tab) {
    setTab(t);
    history.replaceState(null, "", `?tab=${encodeURIComponent(t)}`);
  }
  return (
    <div>
      <h1 className="serif mb-4 text-3xl font-bold">Control room</h1>
      <div role="tablist" className="mb-6 flex flex-wrap gap-1 border-b border-line">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => go(t)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${tab === t ? "border-rust text-rust-dark" : "border-transparent text-muted hover:text-ink"}`}>{t}</button>
        ))}
      </div>
      {tab === "Overview" && <Overview />}
      {tab === "Improve" && <Improve />}
      {tab === "Harness" && <Harness />}
      {tab === "Lessons" && <Lessons />}
      {tab === "Run trace" && <Trace />}
      {tab === "Evals" && <Evals />}
    </div>
  );
}

function useLoad<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => api<T>(path).then((d) => { setData(d); setErr(""); }).catch((e) => setErr(e.message)), [path]);
  useEffect(() => { load(); }, [load]);
  return { data, err, load };
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return <Card><div className="text-xs text-muted">{label}</div><div className="serif mt-1 text-2xl font-bold">{value}</div></Card>;
}

function Overview() {
  const { data: o, err } = useLoad("/api/overview");
  const { data: ev } = useLoad("/api/evals/latest");
  if (err) return <ErrorNote>{err}</ErrorNote>;
  if (!o) return <Spinner />;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Metric label="Stories, 7 days" value={o.stories} />
        <Metric label="Go rate (first pass)" value={pct(o.go_rate)} />
        <Metric label="Cost per article" value={o.cost_per_article == null ? "—" : `$${o.cost_per_article.toFixed(3)}`} />
        <Metric label="Your review time" value={o.review_seconds == null ? "—" : `${(o.review_seconds / 60).toFixed(1)} min`} />
        <Metric label="Open failures" value={o.open_failures} />
      </div>
      <p className="text-sm text-muted">
        Tracing to Opik: {o.tracing ? "on" : "off (set OPIK_API_KEY)"} · Harness PRs to GitHub: {o.github_prs ? "on" : "off (set GITHUB_TOKEN and GITHUB_REPO)"} · Guardrail blocks: {o.guardrail_blocks}
      </p>
      {ev && (
        <p className="text-sm"><b>Latest evals</b> (harness {ev.harness_version}): test {ev.summary.test.passed}/{ev.summary.test.n} passing · hold-out {ev.summary.holdout.passed}/{ev.summary.holdout.n} · flag recall {pct(ev.summary.test.recall)} · sourcing {pct(ev.summary.test.sourcing)}</p>
      )}
      <section>
        <h2 className="mb-2 font-semibold">Adopted harness changes</h2>
        {o.rounds.length === 0 ? <p className="text-sm text-muted">None yet. Run an improvement round from the Improve tab.</p> : (
          <ul className="space-y-2 text-sm">{o.rounds.map((rd: any) => (
            <li key={rd.id}><b>{rd.root_cause.slice(0, 140)}</b> · <span className="text-muted">{rd.files.join(", ")} · {rd.at.slice(0, 10)}</span></li>
          ))}</ul>
        )}
      </section>
    </div>
  );
}

function Improve() {
  const { data, err, load } = useLoad<any[]>("/api/failures");
  const [sel, setSel] = useState("");
  const { busy, error, run, setError } = useAction();
  if (err) return <ErrorNote>{err}</ErrorNote>;
  if (!data) return <Spinner />;
  const fs = data.filter((f) => ["new", "running", "ready", "rejected"].includes(f.status));
  const f = fs.find((x) => x.id === sel);
  const tag: Record<string, string> = { new: "", running: "round running", ready: "waiting for you", rejected: "rejected" };
  return (
    <div>
      <p className="mb-4 max-w-3xl text-sm text-muted">Every rework, kill, guardrail block and failed eval lands here. A round finds the root cause, tries a general fix and a story-type fix, and shows you two outputs blind. You adopt or reject.</p>
      {fs.length === 0 ? <Card>Inbox empty. Run the evals or decide on stories to fill it.</Card> : (
        <div className="grid gap-6 lg:grid-cols-[20rem_1fr]">
          <div>{fs.map((x) => (
            <button key={x.id} onClick={() => { setSel(x.id); setError(""); }}
              className={`mb-2 block w-full rounded-lg border p-3 text-left ${sel === x.id ? "border-rust bg-rust-soft" : "border-line bg-card hover:border-rust/50"}`}>
              <div className="text-sm font-medium">{x.title.slice(0, 70)}</div>
              <div className="mt-1 text-xs text-muted">{x.kind} · {x.domain} · {x.agent}{tag[x.status] ? ` · ${tag[x.status]}` : ""}</div>
            </button>
          ))}</div>
          <div>
            {!f ? <p className="text-muted">Pick a failure on the left.</p> : (
              <div className="space-y-4">
                <h2 className="serif text-xl font-bold">{f.title}</h2>
                <p className="text-sm"><b>Evidence.</b> {f.evidence}</p>
                {error && <ErrorNote>{error}</ErrorNote>}
                {f.status === "running" && <Card>An improvement round is running for this failure.</Card>}
                {busy === "round" && <Card><Spinner label="Reference run, two candidate fixes, probes, composition, final run and evals. This can take a few minutes…" /></Card>}
                {["new", "rejected"].includes(f.status) && !busy && (
                  <div className="flex gap-2">
                    <Btn variant="primary" onClick={async () => { await run("round", () => api(`/api/failures/${f.id}/improve`, { method: "POST" })); load(); }}>Run improvement round</Btn>
                    <Btn onClick={async () => { await run("dismiss", () => api(`/api/failures/${f.id}/dismiss`, { method: "POST" })); setSel(""); load(); }}>Dismiss</Btn>
                  </div>
                )}
                {f.status === "ready" && f.proposal_id && <Proposal id={f.proposal_id} done={() => { setSel(""); load(); }} />}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function Proposal({ id, done }: { id: string; done: () => void }) {
  const { data: p, load } = useLoad<any>(`/api/proposals/${id}`);
  const { busy, error, run } = useAction();
  const { toast, node } = useToast();
  const [pr, setPr] = useState("");
  if (!p) return <Spinner />;
  const comp = p.composition;
  const proposed = p.b_is_proposed ? "B" : "A";
  return (
    <div className="space-y-4">
      {node}
      <p className="text-sm"><b>Root cause</b> ({comp.confidence} confidence, {comp.agent}): {comp.root_cause}</p>
      <details className="text-sm"><summary className="cursor-pointer font-medium text-rust-dark">Candidates tried</summary>
        <ul className="mt-1 list-disc pl-5">{p.candidates.map((c: any, i: number) => <li key={i}><b>{c.kind}</b>: {c.rationale}</li>)}</ul></details>
      <div><h3 className="mb-1 text-sm font-semibold">Proposed change</h3>
        {p.diffs.map((d: any, i: number) => (
          <div key={i} className="mb-2">
            <pre className="overflow-x-auto rounded-md bg-ink p-3 text-xs text-white">{d.lines.length ? d.lines.map((l: string, j: number) => (
              <div key={j} className={l.startsWith("+") ? "text-green-300" : l.startsWith("-") ? "text-red-300" : ""}>{l || " "}</div>)) : "(no change)"}</pre>
            <p className="text-xs text-muted">{d.path}{d.new_file ? " · new file" : ""}</p>
          </div>))}
      </div>
      <div>
        <h3 className="mb-1 text-sm font-semibold">Which output is better?</h3>
        <p className="mb-2 text-xs text-muted">You see them blind, in a random order.</p>
        <div className="grid gap-3 md:grid-cols-2">
          {[["A", p.output_a], ["B", p.output_b]].map(([l, t]) => (
            <Card key={l}><div className="mb-1 font-semibold">{l}</div><pre className="max-h-80 overflow-auto whitespace-pre-wrap font-serif text-sm">{t}</pre></Card>))}
        </div>
      </div>
      {error && <ErrorNote>{error}</ErrorNote>}
      {!p.owner_pick ? (
        <div className="flex gap-2">
          {["A", "B"].map((l) => <Btn key={l} disabled={!!busy} onClick={async () => { await run("pick", () => api(`/api/proposals/${id}/pick`, { body: { pick: l } })); load(); }}>{l} is better</Btn>)}
        </div>
      ) : (
        <>
          <p className="text-sm">You picked <b>{p.owner_pick}</b>. The improver picked <b>{p.improver_pick}</b> ({p.improver_why}). The proposed harness made <b>{proposed}</b>.</p>
          <div><h3 className="mb-1 text-sm font-semibold">Regression check</h3>
            <table className="w-full max-w-xl text-sm"><thead><tr className="text-left text-muted"><th className="py-1">Metric</th><th>Before</th><th>After</th><th /></tr></thead>
              <tbody>{p.metrics.map((m: any) => <tr key={m.name} className="border-t border-line"><td className="py-1">{m.name}</td><td>{m.before}</td><td>{m.after}</td>
                <td className={m.better ? "text-ok" : m.worse ? "text-rust" : ""}>{m.better ? "▲ better" : m.worse ? "▼ worse" : ""}</td></tr>)}</tbody></table>
            <p className="mt-1 text-xs text-muted">Budget used: {p.ledger.runs} runs, {p.ledger.sessions} sessions, ${(p.ledger.cost_usd || 0).toFixed(3)}</p></div>
          {comp.lesson && <p className="text-sm"><b>Lesson to save:</b> {comp.lesson}</p>}
          {pr && <p className="text-sm">Pull request: <a className="text-rust underline" href={pr}>{pr}</a></p>}
          <div className="flex gap-2">
            <Btn variant="primary" disabled={!!busy || p.owner_pick !== proposed} title={p.owner_pick === proposed ? undefined : "You preferred the current harness's output."}
              onClick={async () => { const o = await run("adopt", () => api(`/api/proposals/${id}/adopt`, { method: "POST" })); if (o) { toast("Adopted. The new harness is live."); if (o.pr_url) setPr(o.pr_url); else done(); } }}>Adopt</Btn>
            <Btn disabled={!!busy} onClick={async () => { const o = await run("reject", () => api(`/api/proposals/${id}/reject`, { method: "POST" })); if (o) done(); }}>Reject</Btn>
          </div>
        </>
      )}
    </div>
  );
}

function Harness() {
  const { data, err, load } = useLoad<any>("/api/harness");
  const [path, setPath] = useState("");
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  const [sk, setSk] = useState({ agent: "editor", name: "", body: "" });
  const { error, run, setError } = useAction();
  const { toast, node } = useToast();
  const file = data?.files.find((f: any) => f.path === (path || data?.files[0]?.path));
  useEffect(() => { if (file) setText(file.content); }, [file?.path, file?.content]); // eslint-disable-line
  if (err) return <ErrorNote>{err}</ErrorNote>;
  if (!data || !file) return <Spinner />;
  return (
    <div className="max-w-4xl space-y-3">
      {node}
      <p className="text-sm text-muted">Harness version <b>{data.version}</b>. Edits take effect on the next story. Files changed here or by an adopted proposal show as edited; revert returns the repo version.</p>
      <select className={inputCls} value={file.path} onChange={(e) => { setPath(e.target.value); setError(""); }} aria-label="File">
        {data.files.map((f: any) => <option key={f.path} value={f.path}>{f.path}{f.edited ? "  ✎ edited" : ""}</option>)}
      </select>
      <textarea rows={18} className={`${inputCls} font-mono text-xs`} value={text} onChange={(e) => setText(e.target.value)} aria-label="Content" />
      <input className={inputCls} placeholder="Why this change? (kept in the history)" value={note} onChange={(e) => setNote(e.target.value)} />
      {error && <ErrorNote>{error}</ErrorNote>}
      <div className="flex gap-2">
        <Btn variant="primary" disabled={text === file.content} onClick={async () => { const o = await run("save", () => api(`/api/harness/${file.path}`, { method: "PUT", body: { content: text, note } })); if (o) { toast("Saved"); setNote(""); load(); } }}>Save</Btn>
        <Btn disabled={!file.edited} onClick={async () => { const o = await run("revert", () => api(`/api/harness-revert/${file.path}`, { method: "POST" })); if (o) { toast("Reverted"); load(); } }}>Revert to repo</Btn>
      </div>
      <details className="rounded-lg border border-line bg-card p-4"><summary className="cursor-pointer font-medium">Add a skill file</summary>
        <div className="mt-3 space-y-3">
          <Field label="Agent"><select className={inputCls} value={sk.agent} onChange={(e) => setSk({ ...sk, agent: e.target.value })}>{["editor", "writer", "researcher"].map((a) => <option key={a}>{a}</option>)}</select></Field>
          <Field label="Skill name (lowercase, dashes)"><input className={inputCls} value={sk.name} onChange={(e) => setSk({ ...sk, name: e.target.value })} /></Field>
          <Field label="SKILL.md"><textarea rows={6} className={inputCls} value={sk.body} onChange={(e) => setSk({ ...sk, body: e.target.value })} /></Field>
          <Btn disabled={!sk.name || !sk.body} onClick={async () => { const o = await run("skill", () => api(`/api/harness/${sk.agent}/skills/${sk.name}/SKILL.md`, { method: "PUT", body: { content: sk.body, note: "New skill" } })); if (o) { toast("Skill added"); setSk({ ...sk, name: "", body: "" }); load(); } }}>Create skill</Btn>
        </div></details>
    </div>
  );
}

function Lessons() {
  const { status } = useStatus();
  const { data, err, load } = useLoad<any[]>("/api/lessons");
  const { error, run } = useAction();
  if (err) return <ErrorNote>{err}</ErrorNote>;
  if (!data) return <Spinner />;
  return (
    <div className="max-w-3xl space-y-4">
      <p className="text-sm text-muted">Lessons are saved when you adopt a change, and are added to that story type&apos;s prompts. Retire one that stops helping.</p>
      {error && <ErrorNote>{error}</ErrorNote>}
      {data.length === 0 && <p className="text-sm text-muted">No lessons yet.</p>}
      {status.domains.map((d) => {
        const rows = data.filter((x) => x.domain === d);
        return rows.length === 0 ? null : (
          <section key={d}><h2 className="serif mb-2 text-lg font-bold capitalize">{d}</h2>
            {rows.map((x) => (
              <Card key={x.id} className="mb-2 flex items-start justify-between gap-4">
                <div className={x.retired ? "text-muted line-through" : ""}>{x.text}<div className="text-xs text-muted no-underline">from: {x.source}</div></div>
                <Btn onClick={async () => { await run("l", () => api(`/api/lessons/${x.id}/retire`, { body: { retired: !x.retired } })); load(); }}>{x.retired ? "Restore" : "Retire"}</Btn>
              </Card>))}
          </section>);
      })}
    </div>
  );
}

function Trace() {
  const { data: runs, err } = useLoad<any[]>("/api/runs?limit=40");
  const [id, setId] = useState("");
  const rid = id || runs?.[0]?.id;
  const { data: r } = useLoad<any>(rid ? `/api/runs/${rid}` : "/api/overview");
  if (err) return <ErrorNote>{err}</ErrorNote>;
  if (!runs) return <Spinner />;
  if (!runs.length) return <p className="text-sm text-muted">No runs yet.</p>;
  const tone: Record<string, "ok" | "medium" | "high"> = { pass: "ok", warn: "medium", fail: "high", blocked: "high" };
  return (
    <div className="max-w-4xl space-y-3">
      <select className={inputCls} value={rid} onChange={(e) => setId(e.target.value)} aria-label="Run">
        {runs.map((x) => <option key={x.id} value={x.id}>{x.topic.slice(0, 70)} · {x.state}</option>)}
      </select>
      {r && r.spans && (<>
        <p className="text-xs text-muted">Harness {r.harness_version} · total {r.seconds.toFixed(1)}s · ${r.cost_usd.toFixed(4)}{r.trace_id ? ` · Opik trace ${r.trace_id}` : ""}</p>
        {r.spans.map((s: any, i: number) => (
          <Card key={i}>
            <p className="font-semibold"><span className="capitalize">{s.agent}</span> <span className="text-sm font-normal text-muted">· {s.model} · {s.seconds.toFixed(1)}s · {s.tokens_in}→{s.tokens_out} tokens · ${s.cost_usd.toFixed(4)}</span></p>
            <p className="mt-1 text-sm">{s.summary}</p>
            <p className="mt-1 text-xs text-muted">Harness files: {s.harness_files.join(", ")}</p>
            <ul className="mt-2 space-y-1 text-sm">{s.guardrails.map((g: any, j: number) => <li key={j}><Pill tone={tone[g.status] || "muted"}>{g.status}</Pill> {g.name}: {g.detail}</li>)}</ul>
          </Card>))}
        {r.decision?.action && <p className="text-sm"><b>Decision:</b> {r.decision.action} {r.decision.note || ""}</p>}
      </>)}
    </div>
  );
}

function Evals() {
  const { data: ev, err, load } = useLoad<any>("/api/evals/latest");
  const { busy, error, run } = useAction();
  const { toast, node } = useToast();
  if (err) return <ErrorNote>{err}</ErrorNote>;
  const t = ev?.summary.test, h = ev?.summary.holdout;
  return (
    <div className="space-y-4">
      {node}
      <p className="max-w-3xl text-sm text-muted">Seven saved stories with fixed sources: five test stories feed the improvement loop, two hold-out stories are never tuned on and only check for regressions.</p>
      <Btn variant="primary" disabled={!!busy} onClick={async () => { const o = await run("evals", () => api("/api/evals", { method: "POST" })); if (o) { toast("Evals done. Failed test stories went to the Improve inbox."); load(); } }}>{busy ? "Running every saved story…" : "Run evals"}</Btn>
      {busy && <Spinner label="This can take a minute or two." />}
      {error && <ErrorNote>{error}</ErrorNote>}
      {ev && (<>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Metric label="Test passing" value={`${t.passed}/${t.n}`} /><Metric label="Hold-out passing" value={`${h.passed}/${h.n}`} />
          <Metric label="Risk flag recall" value={pct(t.recall)} /><Metric label="Claim sourcing" value={pct(t.sourcing)} />
        </div>
        <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-muted"><th className="py-1">Story</th><th>Split</th><th>Passed</th><th>Sourcing</th><th>Layout</th><th>Missing flags</th></tr></thead>
          <tbody>{ev.results.map((x: any) => <tr key={x.id} className="border-t border-line"><td className="py-1.5 pr-3">{x.topic}</td><td>{x.split}</td><td>{x.passed ? "✅" : "❌"}</td><td>{x.sourcing_text}</td><td>{x.layout_text}</td><td>{x.missing.join(", ") || "—"}</td></tr>)}</tbody></table></div>
        <p className="text-xs text-muted">Harness {ev.harness_version} · {ev.created_at.slice(0, 16).replace("T", " ")} UTC · ${ev.summary.cost_usd.toFixed(3)}</p>
      </>)}
    </div>
  );
}
