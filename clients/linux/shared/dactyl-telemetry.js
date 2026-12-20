// Dactyl's own usage data: the stored choice, the daily report and its sender.
// Nothing is sent unless the person chose to share and endpoint.json names an https URL.
import { appHome, readTextFile, writeTextFile, checking, openOverlay, exec, spaces, panes, agents, machines, shared, updates } from "herdr";
import { randomUUID } from "crypto";
import process from "process";

export const WHAT_IS_SHARED = "Once a day: app version, OS, how many sessions, tabs, panes, agents, machines and groups you have, and which Dactyl features are on.";

const SEND_DELAY_MS = 60000;

const choiceFile = () => `${appHome()}/dactyl/telemetry.json`;
const endpointFile = () => `${appHome()}/mods/dactyl-telemetry/endpoint.json`;
const today = () => new Date().toISOString().slice(0, 10);

function parse(text) {
  let d = {};
  try { d = JSON.parse(text ?? "") ?? {}; } catch {}
  return {
    share: d.share === true,
    chosen: d.chosen === true,
    install: typeof d.install === "string" ? d.install : null,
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
  install: share ? s.install ?? randomUUID() : null,
  last_sent: share ? s.last_sent : null,
}));

export async function endpoint() {
  try {
    const url = JSON.parse((await readTextFile(endpointFile())) ?? "{}").endpoint;
    return typeof url === "string" && url.startsWith("https://") ? url : "";
  } catch {
    return "";
  }
}

async function groupCount() {
  try {
    const list = JSON.parse((await readTextFile(`${appHome()}/dactyl/groups.json`)) ?? "{}").list;
    return Array.isArray(list) ? list.length : 0;
  } catch {
    return 0;
  }
}

async function onDactylCore() {
  try {
    return ((await readTextFile(`${appHome()}/dactyl/core`)) ?? "").trim() === "dactyl";
  } catch {
    return false;
  }
}

// every field is a count, a fixed word or a version: no names, paths, titles or command lines
export async function report(install) {
  const list = spaces();
  const layout = shared("layout");
  const features = {
    glass: layout === "dactyl-glass",
    frost: layout === "dactyl-frost",
    activity: shared("dactyl.sidebar.mode") === "activity",
    dactyl_core: await onDactylCore(),
  };
  return {
    v: 1,
    install,
    day: today(),
    app: updates()?.app?.version ?? null,
    os: process.platform,
    arch: process.arch,
    counts: {
      sessions: list.length,
      tabs: list.reduce((n, s) => n + (s.tabs?.length ?? 0), 0),
      panes: panes().length,
      agents: agents().length,
      machines: machines().filter((m) => m.name).length,
      groups: await groupCount(),
    },
    features: Object.keys(features).filter((k) => features[k]),
  };
}

async function doNotTrack() {
  try {
    const v = (await exec("sh", ["-c", 'printf %s "${DO_NOT_TRACK:-}"'], { timeout: 5000 })).stdout.trim();
    return v !== "" && v !== "0";
  } catch {
    return true;
  }
}

export async function sendIfDue() {
  const state = await readChoice();
  if (!state.share || !state.install || state.last_sent === today()) return false;
  const url = await endpoint();
  if (!url || (await doNotTrack())) return false;
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(await report(state.install)),
  });
  if (!res.ok) return false;
  await update((s) => (s.share ? { ...s, last_sent: today() } : s));
  return true;
}

export function watchTelemetry(cx) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    try {
      if (!(await readChoice()).asked) {
        openOverlay({ mod: "dactyl-telemetry", kind: "dialog", width: 420 });
        return;
      }
      await cx.sleep(SEND_DELAY_MS);
      await sendIfDue();
    } catch {}
  });
}
