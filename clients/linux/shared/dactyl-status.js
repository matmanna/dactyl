import { div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { terminals, exec, checking } from "herdr";

let cache = { at: 0, map: new Map() };

// address -> what the program last reported: { state, kind, msg, progress, app, title }
function reports() {
  const now = Date.now();
  if (now - cache.at > 150) {
    const map = new Map();
    for (const t of terminals()) if (t.report && typeof t.report === "object") map.set(t.address, t.report);
    cache = { at: now, map };
  }
  return cache.map;
}

export function reportOf(address) {
  return (address && reports().get(address)) || null;
}

const RANK = { blocked: 0, failed: 1, done: 2, working: 3, idle: 4 };

// herdr's status plus the report's own word, so a reported error shows as failed
export function stateOf(status, report) {
  if (report?.state === "error") return "failed";
  return status ?? null;
}

export function mostUrgent(list) {
  return [...list].sort((a, b) => (RANK[a.state] ?? 9) - (RANK[b.state] ?? 9))[0] ?? null;
}

const KIND = { permission: "Needs permission", question: "Has a question", auth: "Needs sign-in" };

// one line saying what the agent wants or is doing, or "" when it said nothing
export function lineOf(state, report) {
  const msg = (report?.msg ?? "").split("\n", 1)[0].trim();
  if (state === "blocked") {
    const kind = KIND[report?.kind] ?? "Needs input";
    return msg ? `${kind}: ${msg}` : kind;
  }
  if (state === "failed") return msg ? `Failed: ${msg}` : "Failed";
  if (state === "working") return msg;
  return "";
}

export function describeState(state, report) {
  if (state === "done") return "Finished, not seen yet";
  if (state === "working") return lineOf(state, report) || "Working";
  return lineOf(state, report);
}

// three dots, the middle one pulsing against the outer two (loop has no phase offset)
export function workingDots(t, gap = 3) {
  const dot = (from, to) => div().size(4).rounded(2).flex_none().bg(t.muted).loop("opacity", { from, to, period: 1100 });
  return h_flex().flex_none().gap(gap).items_center().children([dot(0.3, 1), dot(1, 0.3), dot(0.3, 1)]);
}

// the mark at the end of a row: dots while working, a dot for blocked, failed, or finished and unseen
export function indicator(state, t, size = 7) {
  if (state === "working") return workingDots(t);
  const color = state === "blocked" ? (t.needs ?? t.blocked) : state === "failed" ? t.failed : state === "done" ? t.done : null;
  if (!color) return null;
  const dot = div().size(size).rounded(size / 2).flex_none().bg(color);
  return dot;
}

// agents of one tab or session, each as { state, report, agent }
export function agentStates(agentList) {
  return agentList.map((a) => {
    const report = reportOf(a.address);
    return { state: stateOf(a.status, report), report, agent: a };
  });
}

let host = null;
let asked = false;

// this computer's name and whether it is a laptop (dmi chassis types 8 to 10, 14, 31, 32), read once
export function thisComputer(cx) {
  if (!asked && !checking()) {
    asked = true;
    cx.spawn(async (cx) => {
      const out = async (cmd, args) => { try { return (await exec(cmd, args)).stdout.trim(); } catch { return ""; } };
      const name = await out("hostname", []);
      const chassis = Number(await out("cat", ["/sys/class/dmi/id/chassis_type"]));
      host = { name: name || null, laptop: [8, 9, 10, 14, 31, 32].includes(chassis) };
      cx.notify();
    });
  }
  return host ?? { name: null, laptop: false };
}
