// run: node services/telemetry/test.mjs
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import worker, { totals, MAX_VALUES } from "./worker.js";
import { bucket, firsts, buildReport } from "../../clients/linux/shared/dactyl-usage.js";
import { eq, finish } from "../../clients/linux/tools/harness.mjs";

eq("counts become ranges", [0, 1, 2, 5, 6, 20, 21, undefined].map(bucket), ["0", "1", "2-5", "2-5", "6-20", "6-20", "21+", "0"]);
eq("first report ever", firsts(null, "2026-12-22"), ["ever", "month", "week"]);
eq("next day, same week", firsts("2026-12-22", "2026-12-23"), []);
eq("sunday to monday is a new week", firsts("2026-12-20", "2026-12-21"), ["week"]);
eq("a new month inside one week", firsts("2026-12-31", "2027-01-01"), ["month"]);

const input = {
  dactyl: "0.1.0-beta.1", app: "0.1.21", os: "linux", arch: "x64",
  counts: { sessions: 3, panes: 9, agents: 1, machines: 0 }, features: ["glass"], last: null, today: "2026-12-22",
};
const report = buildReport(input);
eq("the report holds only these fields", Object.keys(report), ["v", "dactyl", "app", "os", "arch", "counts", "features", "first"]);
eq("the server accepts what the window builds", totals(report)?.length, 13);
eq("a source build is accepted", Boolean(totals(buildReport({ ...input, dactyl: null, app: null }))), true);
eq("other names for a platform", buildReport({ ...input, arch: "x86_64" }).arch, "x64");
const refused = {
  "an install id": { ...report, install: "x" }, "an unknown count": { ...report, counts: { tabs: "1" } },
  "an exact count": { ...report, counts: { panes: 9 } }, "an unknown feature": { ...report, features: ["x"] },
  "a repeated feature": { ...report, features: ["glass", "glass"] }, "text as a version": { ...report, dactyl: "/home/me" },
  "an unknown os": { ...report, os: "me" }, "an old report": { ...report, v: 1 }, "a list": [], "nothing": null,
};
for (const [name, value] of Object.entries(refused)) eq(`refused: ${name}`, totals(value), null);

const written = [];
const env = (success = true) => ({
  LIMIT: { limit: async () => ({ success }) },
  DB: { prepare: () => ({ bind: (...row) => row }), batch: async (rows) => written.push(...rows) },
});
const send = async (body, { path = "/v2", method = "POST", ok = true } = {}) => {
  const headers = { "cf-connecting-ip": "192.0.2.7", "content-length": String(body?.length ?? 0) };
  return (await worker.fetch(new Request(`https://x.test${path}`, { method, body, headers }), env(ok))).status;
};
eq("a report is stored", await send(JSON.stringify(report)), 204);
eq("no address is stored", JSON.stringify(written).includes("192.0.2.7"), false);
eq("bad json", await send("{"), 400);
eq("too large", await send("x".repeat(3000)), 413);
const unsized = new Request("https://x.test/v2", { method: "POST", body: new Blob(["{}"]).stream(), duplex: "half" });
eq("no size given", (await worker.fetch(unsized, env())).status, 413);
eq("and its body is not read", unsized.bodyUsed, false);
eq("too many", await send(JSON.stringify(report), { ok: false }), 429);
eq("get", await send(undefined, { method: "GET" }), 405);
eq("another path", await send("{}", { path: "/" }), 404);
eq("refused reports store nothing", written.length, 13);

const db = new DatabaseSync(":memory:");
db.exec(readFileSync(new URL("schema.sql", import.meta.url), "utf8"));
const stored = {
  LIMIT: { limit: async () => ({ success: true }) },
  DB: {
    prepare: (sql) => ({ bind: (...values) => ({ sql, values }) }),
    batch: async (all) => all.forEach(({ sql, values }) => db.prepare(sql).run(...values)),
  },
};
const store = async (dactyl) => {
  const body = JSON.stringify({ ...report, dactyl });
  return (await worker.fetch(new Request("https://x.test/v2", { method: "POST", body, headers: { "content-length": String(body.length) } }), stored)).status;
};
const count = (name, value) => db.prepare("SELECT n FROM totals WHERE name = ? AND value = ?").get(name, value)?.n ?? 0;
await store("0.1.0");
await store("0.2.0");
eq("a version nobody reported before is counted", count("dactyl", "0.2.0"), 1);
for (let i = 0; i < 200; i++) await store(`9.0.${i}`);
eq("a day keeps a limited number of versions", db.prepare("SELECT COUNT(*) AS n FROM totals WHERE name = 'dactyl'").get().n, MAX_VALUES + 1);
eq("the rest are counted together", count("dactyl", "other"), 202 - MAX_VALUES);
await store("0.1.0");
eq("a version seen earlier that day still counts as itself", count("dactyl", "0.1.0"), 2);
eq("no report is lost", [count("reports", "all"), count("os", "linux"), count("app", "0.1.21")], [203, 203, 203]);
db.exec("UPDATE totals SET day = '2000-01-01'");
await store("0.3.0");
eq("the next day starts again", count("dactyl", "0.3.0"), 1);

finish();
