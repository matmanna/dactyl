// run: node services/install/test-worker.mjs
import { readFileSync } from "node:fs";
import { eq, finish } from "../../clients/linux/tools/harness.mjs";

// wrangler imports the script as text, node cannot
const source = readFileSync(new URL("worker.js", import.meta.url), "utf8").replace('import script from "./install.sh";', 'const script = "the script";');
const worker = (await import(`data:text/javascript,${encodeURIComponent(source)}`)).default;

const visit = async (limit, { path = "/", agent = "curl/8.0", put } = {}) => {
  const kept = new Map(), keys = [], waiting = [];
  const env = {
    LIMIT: limit && { limit: async ({ key }) => { keys.push(key); return limit(); } },
    INSTALLS: { get: async (k) => kept.get(k) ?? null, put: put ?? (async (k, v) => void kept.set(k, v)) },
    ASSETS: { fetch: async () => new Response("the script") },
  };
  const headers = { "user-agent": agent, "cf-connecting-ip": "192.0.2.7" };
  const res = await worker.fetch(new Request(`https://x.test${path}`, { headers }), env, { waitUntil: (p) => waiting.push(p) });
  const got = [res.status, await res.text()];
  const settled = await Promise.allSettled(waiting);
  return { got, total: kept.get("total") ?? "0", stored: JSON.stringify([...kept]), keys, clean: settled.every((s) => s.status === "fulfilled") };
};
const served = [200, "the script"];
const yes = () => ({ success: true }), no = () => ({ success: false }), broken = () => { throw new Error("down"); };

for (const [path, agent] of [["/", "curl/8.0"], ["/install", "Wget/1.2"], ["/install.sh", "curl/8.0"], ["/install.ps1", "WindowsPowerShell/5.1"]]) {
  const under = await visit(yes, { path, agent });
  eq(`${path} is served and counted`, [under.got, under.total], [served, "1"]);
  const over = await visit(no, { path, agent });
  eq(`${path} over the limit is served, not counted`, [over.got, over.total], [served, "0"]);
  const down = await visit(broken, { path, agent });
  eq(`${path} is served when the limiter fails`, [down.got, down.total, down.clean], [served, "0", true]);
}
const without = await visit(null);
eq("and when there is no limiter", [without.got, without.clean], [served, true]);
const full = await visit(yes, { put: broken });
eq("and when the count cannot be written", [full.got, full.clean], [served, true]);
const seen = await visit(yes);
eq("the limit is per address, which is not stored", [seen.keys, seen.stored.includes("192.0.2.7")], [["192.0.2.7"], false]);
const browser = await visit(yes, { agent: "Mozilla/5.0" });
eq("a browser is not counted", [browser.got, browser.total, browser.keys], [served, "0", []]);

finish();
