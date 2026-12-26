export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const KEY = "cs_groq_key";

// The Groq key lives in this tab's sessionStorage only. It is sent as a header on each request, never stored server-side.
export const groqKey = {
  get: () => (typeof window === "undefined" ? "" : sessionStorage.getItem(KEY) || ""),
  set: (v: string) => sessionStorage.setItem(KEY, v),
  clear: () => sessionStorage.removeItem(KEY),
};

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const key = groqKey.get();
  if (key) headers["X-Groq-Key"] = key;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(path, {
      method: opts.method || (opts.body !== undefined ? "POST" : "GET"),
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail = "";
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: any) => d.msg).join("; ") : "";
    } catch {
      /* not JSON: a platform error page, for example a timeout */
    }
    if (!detail) {
      detail =
        res.status === 504 || res.status === 502
          ? "The server took too long to answer. The story may still be running: reload in a minute."
          : `Something went wrong (${res.status}).`;
    }
    throw new ApiError(res.status, detail);
  }
  return res.json();
}

export const STATE_LABEL: Record<string, string> = {
  assigned: "Assigned",
  researching: "Researching",
  drafting: "Drafting",
  editing: "Editing",
  awaiting_approval: "Needs your decision",
  approved: "Approved",
  reworking: "Reworking",
  killed: "Killed",
  failed: "Failed",
};
export const WORKING = ["assigned", "researching", "drafting", "editing", "reworking"];
export const STEPS = ["researching", "drafting", "editing", "awaiting_approval"];
export const STEP_LABEL: Record<string, string> = {
  researching: "Researcher reads sources",
  drafting: "Writer drafts",
  editing: "Editor checks",
  awaiting_approval: "Ready for you",
};
