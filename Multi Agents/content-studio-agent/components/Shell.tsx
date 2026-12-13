"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, groqKey } from "@/lib/api";
import { Btn, Card, ErrorNote, Field, inputCls, Spinner } from "./ui";

export interface Status {
  authed: boolean;
  password_required: boolean;
  blocked: boolean;
  mock: boolean;
  server_key: boolean;
  version: string;
  domains: string[];
  max_reworks: number;
  db_problem: string;
}

const Ctx = createContext<{ status: Status; refresh: () => void }>(null as any);
export const useStatus = () => useContext(Ctx);

export default function Shell({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [fail, setFail] = useState("");
  const path = usePathname();

  const refresh = useCallback(() => {
    api<Status>("/api/auth/status")
      .then((s) => {
        setStatus(s);
        setFail("");
      })
      .catch((e) => setFail(e.message));
  }, []);
  useEffect(refresh, [refresh]);

  if (fail)
    return (
      <Centered>
        <ErrorNote>{fail}</ErrorNote>
        <div className="mt-3"><Btn onClick={refresh}>Try again</Btn></div>
      </Centered>
    );
  if (!status)
    return (
      <Centered>
        <Spinner label="Opening the newsroom…" />
      </Centered>
    );
  if (status.db_problem)
    return (
      <Centered>
        <ErrorNote>
          <b>Can&apos;t connect to the database.</b> {status.db_problem}
        </ErrorNote>
        <p className="mt-3 text-sm text-muted">
          Fix <code>DATABASE_URL</code> in the project&apos;s environment variables, redeploy, then reload.
        </p>
        <div className="mt-3"><Btn onClick={refresh}>Check again</Btn></div>
      </Centered>
    );
  if (status.blocked)
    return (
      <Centered>
        <ErrorNote>
          A server Groq key is set but no <code>APP_PASSWORD</code>. Set <code>APP_PASSWORD</code> in the environment variables, or remove{" "}
          <code>GROQ_API_KEY</code> so each person enters their own key.
        </ErrorNote>
      </Centered>
    );
  if (!status.authed) return <Login onDone={refresh} />;

  return (
    <Ctx.Provider value={{ status, refresh }}>
      <header className="border-b border-line bg-card">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="serif text-xl font-bold tracking-tight">
            Content <span className="text-rust">Studio</span>
          </span>
          <nav className="flex gap-1 text-sm">
            <NavLink href="/" active={path === "/"}>Desk</NavLink>
            <NavLink href="/control" active={path.startsWith("/control")}>Control room</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <KeyBox onChange={refresh} />
            {status.password_required && (
              <Btn variant="ghost" onClick={() => api("/api/auth/logout", { method: "POST" }).then(refresh)}>
                Sign out
              </Btn>
            )}
          </div>
        </div>
      </header>
      {status.mock && (
        <div className="border-b border-rust/20 bg-rust-soft text-sm text-rust-dark">
          <div className="mx-auto max-w-7xl px-4 py-2">
            <b>Demo mode.</b> The agents are offline stand-ins working on sample sources. Every flow works; the writing is not real. Add your Groq key
            (top right) to use the real agents.
          </div>
        </div>
      )}
      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
      <footer className="mx-auto max-w-7xl px-4 pb-8 text-xs text-muted">Version {status.version}</footer>
    </Ctx.Provider>
  );
}

function NavLink({ href, active, children }: { href: string; active: boolean; children: ReactNode }) {
  return (
    <Link
      href={href}
      className={`rounded-md px-3 py-1.5 font-medium ${active ? "bg-rust-soft text-rust-dark" : "text-muted hover:text-ink"}`}
    >
      {children}
    </Link>
  );
}

function Centered({ children }: { children: ReactNode }) {
  return <div className="mx-auto mt-24 max-w-md px-4">{children}</div>;
}

function Login({ onDone }: { onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      await api("/api/auth/login", { body: { password: pw } });
      onDone();
    } catch (x: any) {
      setErr(x.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Centered>
      <h1 className="serif mb-1 text-3xl font-bold">
        Content <span className="text-rust">Studio</span>
      </h1>
      <p className="mb-5 text-sm text-muted">Bangalore city news, written by three agents and decided by you.</p>
      <Card>
        <form onSubmit={submit} className="space-y-3">
          <Field label="Password">
            <input type="password" autoFocus className={inputCls} value={pw} onChange={(e) => setPw(e.target.value)} />
          </Field>
          {err && <ErrorNote>{err}</ErrorNote>}
          <Btn type="submit" variant="primary" disabled={busy || !pw} className="w-full">
            {busy ? "Opening…" : "Open"}
          </Btn>
        </form>
      </Card>
    </Centered>
  );
}

function KeyBox({ onChange }: { onChange: () => void }) {
  const [has, setHas] = useState(false);
  const [open, setOpen] = useState(false);
  const [val, setVal] = useState("");
  const [err, setErr] = useState("");
  const { status } = useStatus();
  useEffect(() => setHas(!!groqKey.get()), []);
  if (status.server_key) return <span className="text-xs text-muted">Using the server&apos;s Groq key</span>;
  function save(e: React.FormEvent) {
    e.preventDefault();
    if (!val.trim().startsWith("gsk_")) return setErr("A Groq key starts with gsk_. Create one at console.groq.com/keys.");
    groqKey.set(val.trim());
    setVal("");
    setErr("");
    setHas(true);
    setOpen(false);
    onChange();
  }
  return (
    <div className="relative">
      {has ? (
        <span className="flex items-center gap-2 text-sm">
          <span className="text-ok">● Real agents on</span>
          <Btn variant="ghost" onClick={() => { groqKey.clear(); setHas(false); onChange(); }}>Forget key</Btn>
        </span>
      ) : (
        <Btn onClick={() => setOpen(!open)}>Add Groq key</Btn>
      )}
      {open && !has && (
        <Card className="absolute right-0 top-11 z-30 w-80 shadow-lg">
          <form onSubmit={save} className="space-y-2">
            <input
              type="password"
              autoFocus
              placeholder="gsk_…"
              className={inputCls}
              value={val}
              onChange={(e) => setVal(e.target.value)}
              aria-label="Groq API key"
            />
            {err && <p className="text-xs text-rust-dark">{err}</p>}
            <Btn type="submit" variant="primary" className="w-full">Use real agents</Btn>
            <p className="text-xs text-muted">
              Kept in this browser tab only and sent with your requests. It is never saved or logged on the server.
            </p>
          </form>
        </Card>
      )}
    </div>
  );
}
