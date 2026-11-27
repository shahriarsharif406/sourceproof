// fetch helpers + NDJSON stream reader
export async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

export class ApiError extends Error {
  constructor(code, message, status) { super(message); this.code = code; this.status = status; }
}

/** POST /api/verify?stream=1 and call onEvent for every NDJSON line. Rejects with ApiError / TypeError (offline). */
export async function streamVerify(body, onEvent, faults) {
  const q = new URLSearchParams({ stream: "1" });
  if (faults) q.set("faults", faults);
  const r = await fetch(`/api/verify?${q}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) {
    let e = { code: "internal", message: "Something went wrong on our side. Please try again." };
    try { e = (await r.json()).error || e; } catch { /* keep default */ }
    throw new ApiError(e.code, e.message, r.status);
  }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (line) onEvent(JSON.parse(line));
    }
  }
  if (buf.trim()) onEvent(JSON.parse(buf));
}
