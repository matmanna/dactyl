// run: node services/telemetry/test.mjs
import worker, { totals } from "./worker.js";
import { bucket, firsts, buildReport } from "../../clients/linux/shared/dactyl-usage.js";

let failed = 0;
const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${name.padEnd(62)}${ok ? "yes" : `NO  got ${JSON.stringify(got)} want ${JSON.stringify(want)}`}`);
};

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

process.exit(failed ? 1 : 0);
