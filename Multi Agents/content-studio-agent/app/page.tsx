"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, STATE_LABEL, STEP_LABEL, STEPS, WORKING } from "@/lib/api";
import { useStatus } from "@/components/Shell";
import { Btn, Card, ErrorNote, Field, inputCls, Pill, Spinner, useAction, useToast } from "@/components/ui";

export default function Desk() {
  const [runs, setRuns] = useState<any[] | null>(null);
  const [sel, setSel] = useState<string>("");

  const load = useCallback(() => api("/api/runs?limit=60").then(setRuns).catch(() => setRuns((r) => r || [])), []);
  useEffect(() => {
    load();
    setSel(new URLSearchParams(location.search).get("run") || "");
  }, [load]);

  function pick(id: string) {
    setSel(id);
    history.replaceState(null, "", id ? `?run=${id}` : "/");
  }

  const waiting = (runs || []).filter((r) => r.state === "awaiting_approval");
  const rest = (runs || []).filter((r) => r.state !== "awaiting_approval");

  return (
    <div className="grid gap-8 lg:grid-cols-[22rem_1fr]">
      <aside className="space-y-6">
        <Assign onCreated={(id) => { load(); pick(id); }} defaultOpen={runs !== null && runs.length === 0} />
        <section>
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">Needs your decision · {waiting.length}</h2>
          {runs === null ? <Spinner /> : waiting.length === 0 ? <p className="text-sm text-muted">Nothing waiting.</p> : waiting.map((r) => <Row key={r.id} r={r} on={sel === r.id} pick={pick} />)}
        </section>
        {rest.length > 0 && (
          <section>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">Recent</h2>
            {rest.slice(0, 20).map((r) => <Row key={r.id} r={r} on={sel === r.id} pick={pick} />)}
          </section>
        )}
      </aside>
      <section>
        {sel ? <Story key={sel} id={sel} onChange={load} onGone={() => pick("")} /> : (
          <div className="rounded-lg border border-dashed border-line p-10 text-center">
            <p className="serif text-xl">Pick a story on the left, or assign a new one.</p>
            <p className="mt-2 text-sm text-muted">The researcher reads the sources, the writer drafts, the editor flags the risks. You decide.</p>
          </div>
        )}
      </section>
    </div>
  );
}

function Row({ r, on, pick }: { r: any; on: boolean; pick: (id: string) => void }) {
  return (
    <button
      onClick={() => pick(r.id)}
      className={`mb-2 block w-full rounded-lg border p-3 text-left transition-colors ${on ? "border-rust bg-rust-soft" : "border-line bg-card hover:border-rust/50"}`}
    >
      <div className="text-sm font-medium leading-snug">{r.topic}</div>
      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted">
        <span className="capitalize">{r.domain}</span>
        <span>·</span>
        <span>{STATE_LABEL[r.state] || r.state}</span>
        {r.high_flags > 0 && <Pill tone="high">{r.high_flags} high flag{r.high_flags > 1 ? "s" : ""}</Pill>}
      </div>
    </button>
  );
}

function Assign({ onCreated, defaultOpen }: { onCreated: (id: string) => void; defaultOpen: boolean }) {
  const { status } = useStatus();
  const [open, setOpen] = useState(defaultOpen);
  useEffect(() => { if (defaultOpen) setOpen(true); }, [defaultOpen]);
  const [f, setF] = useState({ topic: "", angle: "", domain: "civic", urls: "" });
  const { busy, error, run } = useAction();
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const r = await run("assign", () =>
      api("/api/runs?wait=false", { body: { topic: f.topic, angle: f.angle, domain: f.domain, source_urls: f.urls.split("\n").map((u) => u.trim()).filter(Boolean) } }),
    );
    if (r) {
      setF({ topic: "", angle: "", domain: f.domain, urls: "" });
      onCreated(r.id); // the story view starts the agents and shows progress
    }
  }
  return (
    <Card>
      <button className="flex w-full items-center justify-between text-left font-semibold" onClick={() => setOpen(!open)} aria-expanded={open}>
        Assign a story <span className="text-rust">{open ? "–" : "+"}</span>
      </button>
      {open && (
        <form onSubmit={submit} className="mt-3 space-y-3">
          <Field label="Topic">
            <input className={inputCls} value={f.topic} onChange={(e) => setF({ ...f, topic: e.target.value })} placeholder="BBMP desilting of stormwater drains before monsoon" />
          </Field>
          <Field label="Angle">
            <textarea rows={2} className={inputCls} value={f.angle} onChange={(e) => setF({ ...f, angle: e.target.value })} placeholder="Is the work on time, and which wards are behind?" />
          </Field>
          <Field label="Story type">
            <select className={inputCls} value={f.domain} onChange={(e) => setF({ ...f, domain: e.target.value })}>
              {status.domains.map((d) => <option key={d} value={d}>{d[0].toUpperCase() + d.slice(1)}</option>)}
            </select>
          </Field>
          <Field label="Source links (optional, one per line)" hint="Paste article links if search can't find sources.">
            <textarea rows={2} className={inputCls} value={f.urls} onChange={(e) => setF({ ...f, urls: e.target.value })} />
          </Field>
          {error && <ErrorNote>{error}</ErrorNote>}
          <Btn type="submit" variant="primary" disabled={!!busy || f.topic.trim().length < 5} className="w-full">{busy ? "Assigning…" : "Assign"}</Btn>
        </form>
      )}
    </Card>
  );
}

function Story({ id, onChange, onGone }: { id: string; onChange: () => void; onGone: () => void }) {
  const [r, setR] = useState<any>(null);
  const [err, setErr] = useState("");
  const processing = useRef(false);
  const [working, setWorking] = useState(false);
  const { toast, node } = useToast();

  const load = useCallback(async () => {
    try {
      const x = await api(`/api/runs/${id}`);
      setR(x);
      return x;
    } catch (e: any) {
      if (e.status === 404) onGone();
      else setErr(e.message);
    }
  }, [id, onGone]);

  // Run the agents inside one long request while polling the story to show which agent is working.
  const process = useCallback(async () => {
    if (processing.current) return;
    processing.current = true;
    setWorking(true);
    setErr("");
    try {
      await api(`/api/runs/${id}/process`, { method: "POST" });
    } catch (e: any) {
      if (e.status !== 409) setErr(e.message);
    } finally {
      processing.current = false;
      setWorking(false);
      await load();
      onChange();
    }
  }, [id, load, onChange]);

  useEffect(() => {
    load().then((x) => { if (x && x.state === "assigned") process(); });
  }, [load, process]);

  useEffect(() => {
    if (!working && !(r && WORKING.includes(r.state))) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [working, r?.state, load]);

  if (!r) return err ? <ErrorNote>{err}</ErrorNote> : <Spinner label="Opening story…" />;
  const live = working || WORKING.includes(r.state);
  const art = r.edited?.article;
  const flags: any[] = r.edited?.flags || [];

  return (
    <div>
      {node}
      <p className="mb-3 text-xs text-muted">
        <span className="capitalize">{r.domain}</span> · {STATE_LABEL[r.state] || r.state} · {r.seconds.toFixed(0)}s · ${r.cost_usd.toFixed(3)} · harness {r.harness_version}
      </p>
      {err && <div className="mb-3"><ErrorNote>{err}</ErrorNote></div>}
      {live && <Progress state={r.state} />}
      {r.state === "failed" && (
        <div className="mb-4 space-y-2">
          <ErrorNote>The pipeline stopped: {r.error}</ErrorNote>
          <Btn variant="primary" onClick={async () => { await api(`/api/runs/${id}/retry?wait=false`, { method: "POST" }).catch((e) => setErr(e.message)); await load(); process(); }}>Retry</Btn>
        </div>
      )}
      {!live && ["assigned", "reworking"].includes(r.state) && <Btn variant="primary" onClick={process}>Run the agents now</Btn>}
      {!art && !live && r.state !== "failed" && <p className="text-sm text-muted">No article yet.</p>}
      {art && (
        <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
          <article className={`rounded-lg border border-line bg-card p-6 ${live ? "opacity-60" : ""}`}>
            <h1 className="serif mb-3 text-3xl font-bold leading-tight">{art.headline}</h1>
            <p className="serif mb-4 text-[1.05rem] leading-relaxed"><b className="text-xs tracking-wide">{art.dateline}</b> {art.intro.text}</p>
            {art.body.map((p: any, i: number) => {
              const flagged = flags.some((f) => f.where === `paragraph ${i + 1}`);
              return (
                <p key={i} className={`serif mb-4 text-[1.05rem] leading-relaxed ${flagged ? "border-l-4 border-rust pl-3" : ""}`}>{p.text}</p>
              );
            })}
            {art.closing?.text && <p className="serif text-[1.05rem] leading-relaxed">{art.closing.text}</p>}
            <details className="mt-6 text-sm">
              <summary className="cursor-pointer font-medium text-rust-dark">Sources and claims</summary>
              <ul className="mt-2 space-y-1">
                {r.sources.map((s: any) => (
                  <li key={s.id}><b>{s.id}</b> <a className="text-rust underline" href={s.url} target="_blank" rel="noreferrer">{s.title}</a></li>
                ))}
                {(r.brief?.claims || []).map((c: any) => (
                  <li key={c.id} className="text-muted"><code>{c.id}</code> {c.text} <i>“{c.quote}”</i> ({c.source_ids.join(", ")})</li>
                ))}
              </ul>
            </details>
            {r.edited.edits_made?.length > 0 && (
              <details className="mt-3 text-sm">
                <summary className="cursor-pointer font-medium text-rust-dark">What the editor changed</summary>
                <ul className="mt-2 list-disc pl-5 text-muted">{r.edited.edits_made.map((e: string, i: number) => <li key={i}>{e}</li>)}</ul>
              </details>
            )}
          </article>
          <div className="space-y-4">
            <FlagList r={r} flags={flags} reload={load} setErr={setErr} />
            <Decide r={r} reload={async () => { await load(); onChange(); }} process={process} setErr={setErr} toast={toast} />
          </div>
        </div>
      )}
    </div>
  );
}

function Progress({ state }: { state: string }) {
  const idx = STEPS.indexOf(state === "assigned" || state === "reworking" ? "researching" : state);
  return (
    <Card className="mb-4">
      <ol className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
        {STEPS.slice(0, 3).map((s, i) => (
          <li key={s} className={`flex items-center gap-2 ${i < idx ? "text-ok" : i === idx ? "font-semibold text-rust-dark" : "text-muted"}`}>
            {i < idx ? "✓" : i === idx ? <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-line border-t-rust" /> : "○"}
            {STEP_LABEL[s]}
          </li>
        ))}
      </ol>
      <p className="mt-2 text-xs text-muted">This takes up to a minute. You can leave this page open.</p>
    </Card>
  );
}

function FlagList({ r, flags, reload, setErr }: { r: any; flags: any[]; reload: () => void; setErr: (s: string) => void }) {
  const decided = r.state !== "awaiting_approval";
  return (
    <section>
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">Flags · {flags.length}</h2>
      {flags.length === 0 && <p className="text-sm text-muted">The editor raised no flags.</p>}
      {flags.map((f, i) => {
        const acked = r.acks.includes(i);
        return (
          <Card key={i} className={`mb-2 ${f.severity === "high" ? "border-rust/50" : ""}`}>
            <div className="mb-1 flex items-center gap-2">
              <Pill tone={f.severity}>{f.severity}</Pill>
              <span className="text-sm font-semibold">{f.type}</span>
              <span className="text-xs text-muted">{f.where}</span>
            </div>
            <p className="text-sm">{f.text}</p>
            {f.severity === "high" && (
              <label className="mt-2 flex items-center gap-2 text-sm">
                <input type="checkbox" checked={acked} disabled={decided} className="h-4 w-4 accent-[#b4441e]"
                  onChange={(e) => api(`/api/runs/${r.id}/acknowledge`, { body: { index: i, acknowledged: e.target.checked } }).then(reload).catch((x) => setErr(x.message))} />
                I checked this
              </label>
            )}
          </Card>
        );
      })}
    </section>
  );
}

function Decide({ r, reload, process, setErr, toast }: { r: any; reload: () => Promise<void>; process: () => Promise<void>; setErr: (s: string) => void; toast: (s: string) => void }) {
  const { status } = useStatus();
  const [panel, setPanel] = useState<"" | "rework" | "kill">("");
  const [agent, setAgent] = useState("writer");
  const [note, setNote] = useState("");
  const { busy, run } = useAction();
  if (r.state !== "awaiting_approval") {
    const d = r.decision;
    return d && d.action ? <Card><b className="capitalize">{d.action}</b>{d.note ? ` — ${d.note}` : ""}</Card> : null;
  }
  const guard = (fn: () => Promise<any>, label: string, ok: string) => async () => {
    setErr("");
    const out = await run(label, fn).catch((e) => { setErr(e.message); });
    await reload();
    if (out !== undefined) { toast(ok); setPanel(""); setNote(""); }
  };
  async function safe<T>(p: Promise<T>) {
    try { return await p; } catch (e: any) { setErr(e.message); throw e; }
  }
  return (
    <section>
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">Your decision</h2>
      <Btn variant="primary" className="w-full" disabled={!r.can_approve || !!busy} title={r.approve_blocker || undefined}
        onClick={guard(() => safe(api(`/api/runs/${r.id}/approve`, { body: { note: "" } })), "approve", "Approved")}>Approve</Btn>
      {!r.can_approve && <p className="mt-1 text-xs text-muted">{r.approve_blocker}</p>}
      <div className="mt-2 grid grid-cols-2 gap-2">
        <Btn disabled={r.rework_count >= status.max_reworks} onClick={() => setPanel(panel === "rework" ? "" : "rework")}>Rework</Btn>
        <Btn variant="danger" onClick={() => setPanel(panel === "kill" ? "" : "kill")}>Kill</Btn>
      </div>
      {r.rework_count > 0 && <p className="mt-1 text-xs text-muted">Reworked {r.rework_count} of {status.max_reworks} times.</p>}
      {panel === "rework" && (
        <Card className="mt-2 space-y-2">
          <div className="flex gap-3 text-sm">
            {["writer", "researcher", "editor"].map((a) => (
              <label key={a} className="flex items-center gap-1 capitalize"><input type="radio" name="agent" checked={agent === a} onChange={() => setAgent(a)} className="accent-[#b4441e]" />{a}</label>
            ))}
          </div>
          <textarea rows={3} className={inputCls} placeholder="What should change?" value={note} onChange={(e) => setNote(e.target.value)} />
          <Btn variant="primary" disabled={!!busy || !note.trim()} onClick={async () => {
            setErr("");
            try {
              await api(`/api/runs/${r.id}/rework?wait=false`, { body: { agent, note } });
              setPanel(""); setNote("");
              await reload();
              await process();
            } catch (e: any) { setErr(e.message); }
          }}>Send back</Btn>
        </Card>
      )}
      {panel === "kill" && (
        <Card className="mt-2 space-y-2">
          <textarea rows={3} className={inputCls} placeholder="Why kill it?" value={note} onChange={(e) => setNote(e.target.value)} />
          <Btn variant="danger" disabled={!!busy || !note.trim()} onClick={guard(() => safe(api(`/api/runs/${r.id}/kill`, { body: { reason: note } })), "kill", "Killed")}>Kill story</Btn>
        </Card>
      )}
    </section>
  );
}
