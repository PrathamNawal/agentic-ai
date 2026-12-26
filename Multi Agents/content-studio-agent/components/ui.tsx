"use client";
import { ReactNode, useEffect, useState } from "react";

export function Btn({
  children,
  onClick,
  variant = "secondary",
  disabled,
  title,
  className = "",
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "danger" | "ghost";
  disabled?: boolean;
  title?: string;
  className?: string;
  type?: "button" | "submit";
}) {
  const styles = {
    primary: "bg-rust text-white hover:bg-rust-dark border-rust",
    secondary: "bg-card text-ink hover:bg-rust-soft border-line",
    danger: "bg-card text-rust hover:bg-rust-soft border-rust",
    ghost: "bg-transparent text-muted hover:text-ink border-transparent",
  }[variant];
  return (
    <button
      type={type}
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={`rounded-md border px-3.5 py-2 text-sm font-medium transition-colors ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-line bg-card p-4 ${className}`}>{children}</div>;
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}

export const inputCls =
  "w-full rounded-md border border-line bg-white px-3 py-2 text-sm placeholder:text-muted/70 focus:border-rust";

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-line border-t-rust" />
      {label}
    </span>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="rounded-md border border-rust/40 bg-rust-soft px-3 py-2 text-sm text-rust-dark">
      {children}
    </div>
  );
}

export function Pill({ children, tone = "muted" }: { children: ReactNode; tone?: "muted" | "high" | "medium" | "info" | "ok" }) {
  const t = {
    muted: "bg-line/60 text-muted",
    high: "bg-rust-soft text-rust-dark",
    medium: "bg-amber-100 text-warn",
    info: "bg-sky-100 text-sky-800",
    ok: "bg-green-100 text-ok",
  }[tone];
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}

export function Toast({ message, onDone }: { message: string; onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, 3500);
    return () => clearTimeout(t);
  }, [message, onDone]);
  return (
    <div role="status" className="fixed bottom-5 right-5 z-50 rounded-md bg-ink px-4 py-2.5 text-sm text-white shadow-lg">
      {message}
    </div>
  );
}

export function useToast() {
  const [msg, setMsg] = useState("");
  const node = msg ? <Toast message={msg} onDone={() => setMsg("")} /> : null;
  return { toast: setMsg, node };
}

export function useAction() {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  async function run<T>(label: string, fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(label);
    setError("");
    try {
      return await fn();
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setBusy("");
    }
  }
  return { busy, error, run, setError };
}
