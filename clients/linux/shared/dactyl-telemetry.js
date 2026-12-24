// Dactyl's own usage data: the stored choice, the daily report and its sender.
// Nothing is sent unless the person chose to share and endpoint.json names an https URL.
import { appHome, readTextFile, writeTextFile, checking, openOverlay, exec, spaces, panes, agents, machines, shared, updates } from "herdr";
import process from "process";
import { buildReport } from "./dactyl-usage.js";
import { installedVersion } from "./dactyl-update.js";

export const DETAILS_URL = "https://dactyl.fly/components#telemetry";

const SEND_DELAY_MS = 60000;
const AGAIN_MS = 6 * 3600000;

const choiceFile = () => `${appHome()}/dactyl/telemetry.json`;
const endpointFile = () => `${appHome()}/mods/dactyl-telemetry/endpoint.json`;
const today = () => new Date().toISOString().slice(0, 10);

function parse(text) {
  let d = {};
  try { d = JSON.parse(text ?? "") ?? {}; } catch {}
  return {
    share: d.share === true,
    chosen: d.chosen === true,
    last_sent: typeof d.last_sent === "string" ? d.last_sent : null,
  };
}

export async function readChoice() {
  const text = await readTextFile(choiceFile());
  return { asked: text !== null, ...parse(text) };
}

async function update(change) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const text = await readTextFile(choiceFile());
    const next = change(parse(text));
    try {
      await writeTextFile(choiceFile(), JSON.stringify(next, null, 2) + "\n", text);
      return next;
    } catch {}
  }
  return null;
}

export const markAsked = () => update((s) => s);

export const choose = (share) => update((s) => ({
  share,
  chosen: true,
  last_sent: s.last_sent,
}));

export async function endpoint() {
  try {
    const url = JSON.parse((await readTextFile(endpointFile())) ?? "{}").endpoint;
    return typeof url === "string" && url.startsWith("https://") ? url : "";
  } catch {
    return "";
  }
}

async function onDactylCore() {
  try {
    return ((await readTextFile(`${appHome()}/dactyl/core`)) ?? "").trim() === "dactyl";
  } catch {
    return false;
  }
}

// every field is a range, a fixed word or a version: no ids, names, paths, titles or command lines
export async function report(last) {
  const layout = shared("layout");
  const features = {
    glass: layout === "dactyl-glass",
    frost: layout === "dactyl-frost",
    activity: shared("dactyl.sidebar.mode") === "activity",
    dactyl_core: await onDactylCore(),
  };
  return buildReport({
    dactyl: await installedVersion().catch(() => null),
    app: updates()?.app?.version,
    os: process.platform,
    arch: process.arch,
    counts: {
      sessions: spaces().length,
      panes: panes().length,
      agents: agents().length,
      machines: machines().filter((m) => m.name).length,
    },
    features: Object.keys(features).filter((k) => features[k]),
    last,
    today: today(),
  });
}

async function doNotTrack() {
  try {
    const ask = /^win/.test(process.platform) ? ["cmd", ["/c", "echo %DO_NOT_TRACK%"]] : ["sh", ["-c", 'printf %s "${DO_NOT_TRACK:-}"']];
    const v = (await exec(...ask, { timeout: 5000 })).stdout.trim();
    return !["", "0", "%DO_NOT_TRACK%"].includes(v);
  } catch {
    return true;
  }
}

export async function sendIfDue() {
  const state = await readChoice();
  if (!state.share || state.last_sent === today()) return false;
  const url = await endpoint();
  if (!url || (await doNotTrack())) return false;
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(await report(state.last_sent)),
  });
  if (!res.ok) return false;
  await update((s) => (s.share ? { ...s, last_sent: today() } : s));
  return true;
}

export function watchTelemetry(cx, { ask = true } = {}) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    try {
      if (ask && !(await readChoice()).asked && !(await doNotTrack())) openOverlay({ mod: "dactyl-telemetry", kind: "dialog", frame: "none", width: 420 });
    } catch {}
    await cx.sleep(SEND_DELAY_MS);
    for (;;) {
      try { await sendIfDue(); } catch {}
      await cx.sleep(AGAIN_MS);
    }
  });
}
