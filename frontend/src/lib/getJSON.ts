/**
 * GET JSON that survives a weak connection: each attempt has a time limit, and network errors, timeouts,
 * rate limits and server errors are retried with a short backoff. Resolves to null when every attempt fails,
 * so callers can show an empty or retry state instead of hanging.
 */
export async function getJSON<T = any>(url: string, { timeoutMs = 25000, retries = 2 }: { timeoutMs?: number; retries?: number } = {}): Promise<T | null> {
  for (let attempt = 0; attempt <= retries; attempt++) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const r = await fetch(url, { signal: ctl.signal });
      if (r.ok) return (await r.json()) as T;
      if (r.status < 500 && r.status !== 429) return null; // a real "no" (bad input, not found): retrying won't change it
    } catch {
      /* offline, dropped or timed out: try again */
    } finally {
      clearTimeout(timer);
    }
    if (attempt < retries) await new Promise(res => setTimeout(res, 800 * 2 ** attempt));
  }
  return null;
}

/** POST JSON with a time limit and a readable error. Not retried: the caller decides. */
export async function postJSON<T = any>(url: string, body: unknown, timeoutMs = 90000): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: ctl.signal });
    const d = await r.json().catch(() => null);
    if (!r.ok) throw new Error(d?.detail || `Request failed (${r.status})`);
    return d as T;
  } catch (e: any) {
    if (e?.name === "AbortError") throw new Error("This is taking longer than usual. Check your connection and try again.");
    if (e instanceof TypeError) throw new Error("Couldn't reach Autopsy. Check your connection and try again.");
    throw e;
  } finally {
    clearTimeout(timer);
  }
}
