const MAX_BYTES = 2048;
// a day keeps this many different values of one name, and counts the rest as "other"
export const MAX_VALUES = 50;
const ADD = `INSERT INTO totals (day, name, value, n)
  SELECT ?1, ?2, CASE
    WHEN EXISTS (SELECT 1 FROM totals WHERE day = ?1 AND name = ?2 AND value = ?3)
      OR (SELECT COUNT(*) FROM totals WHERE day = ?1 AND name = ?2) < ${MAX_VALUES} THEN ?3
    ELSE 'other' END, 1
  WHERE true
  ON CONFLICT (day, name, value) DO UPDATE SET n = n + 1`;
const VERSION = /^\d{1,4}\.\d{1,4}\.\d{1,4}(-[0-9a-z.]{1,20})?$/;
const BUCKETS = ["0", "1", "2-5", "6-20", "21+"];
const COUNTS = ["sessions", "panes", "agents", "machines"];
const FEATURES = ["glass", "frost", "activity", "dactyl_core"];
const FIRSTS = ["ever", "month", "week"];
const OS = ["linux", "darwin", "win32"];
const ARCH = ["x64", "arm64"];

const keys = (v, allowed) => v && typeof v === "object" && !Array.isArray(v) && Object.keys(v).every((k) => allowed.includes(k));
const subset = (v, allowed) => Array.isArray(v) && new Set(v).size === v.length && v.every((x) => allowed.includes(x));

// the [name, value] totals one report adds to, or null when it holds anything unexpected
export function totals(r) {
  if (!keys(r, ["v", "dactyl", "app", "os", "arch", "counts", "features", "first"]) || r.v !== 2) return null;
  const version = (v) => v === "unknown" || (typeof v === "string" && VERSION.test(v));
  if (!version(r.dactyl) || !version(r.app)) return null;
  if (!OS.includes(r.os) || !ARCH.includes(r.arch)) return null;
  if (!keys(r.counts, COUNTS) || !Object.values(r.counts).every((b) => BUCKETS.includes(b))) return null;
  if (!subset(r.features, FEATURES) || !subset(r.first, FIRSTS)) return null;
  return [
    ["reports", "all"], ["dactyl", r.dactyl], ["app", r.app], ["os", r.os], ["arch", r.arch],
    ...Object.entries(r.counts),
    ...r.features.map((f) => ["feature", f]),
    ...r.first.map((f) => ["first", f]),
  ];
}

const reply = (status) => new Response(null, { status, headers: { "cache-control": "no-store" } });

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== "/v2") return reply(404);
    if (request.method !== "POST") return reply(405);
    // the address is only this short-lived limiter's key: it is never stored or logged
    const { success } = await env.LIMIT.limit({ key: request.headers.get("cf-connecting-ip") ?? "none" });
    if (!success) return reply(429);
    if (!(Number(request.headers.get("content-length") ?? NaN) <= MAX_BYTES)) return reply(413);
    let rows = null;
    try {
      const text = await request.text();
      if (text.length <= MAX_BYTES) rows = totals(JSON.parse(text));
    } catch {}
    if (!rows) return reply(400);
    const day = new Date().toISOString().slice(0, 10);
    const add = env.DB.prepare(ADD);
    await env.DB.batch(rows.map(([name, value]) => add.bind(day, name, value)));
    return reply(204);
  },
};
