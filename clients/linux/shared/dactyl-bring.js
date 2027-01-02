// what a Herdr, Rex or Ghostty setup on this computer has, and copying it: setup/bring-over.py find and apply
import { exec, appHome, readTextFile, writeTextFile, openOverlay } from "herdr";

const FIND_MS = 20000;
const APPLY_MS = 600000;

const COULD_NOT = "Could not be copied";

export const CARD = { mod: "dactyl-copying", width: 460, height: 108 };
// under the top bar, clear of the buttons a page has at its foot
const TOP = 60;

// whether a copy runs and what copies left to take back: see bring-over.py state. null when nothing can be said
export async function copyState() {
  try {
    const r = await tool(["state"], FIND_MS);
    return r?.code === 0 ? JSON.parse(r.stdout) : null;
  } catch {
    return null;
  }
}

// a write is turned down unless it names what the file holds now
export async function stopCopy(run) {
  const path = `${appHome()}/dactyl/bring-over.stop`;
  try {
    const now = await readTextFile(path);
    if (now !== run) await writeTextFile(path, run, now);
  } catch {
    // a second press got there first
  }
}

// verb: remove or restore, see bring-over.py
export async function takeBack(verb, ...args) {
  try {
    const r = await tool([verb, ...args], APPLY_MS);
    return JSON.parse(r.stdout.trim().split("\n").pop());
  } catch {
    return { state: "failed", message: "Something else is still being copied" };
  }
}

// true for a press that is not part of the one that showed the button: a double click, and a held key that
// arrives as one press after another, never come this far apart
export function settled(ms = 800) {
  let last = Date.now();
  return () => {
    const now = Date.now();
    const ok = now - last >= ms;
    last = now;
    return ok;
  };
}

// progress and Stop stay on screen whatever is closed. it outlives the page that started the copy
function showCard(run) {
  const view = globalThis.window?.viewport_size?.();
  openOverlay({ ...CARD, kind: "window", frame: "none", key: CARD.mod, props: { run },
    ...(view ? { at: { x: Math.max(0, view.width - CARD.width - 16), y: TOP } } : {}) });
}

const makesShells = (id) => id.endsWith(".sessions:copy") || (id.endsWith(".sessions") && id !== "rex.sessions");

const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

async function tool(args, timeout) {
  const updater = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  const script = updater.replace(/update\.py$/, "bring-over.py");
  // windows has no python of its own, and its updater is another file
  if (!script || script === updater) return null;
  return exec("python3", [script, ...args, "--home", appHome()], { timeout });
}

// null when nothing can be said: see bring-over.py for what it holds
export async function findSetups() {
  try {
    const r = await tool(["find", "--json"], FIND_MS);
    const found = r?.code === 0 ? JSON.parse(r.stdout) : null;
    return found?.version === 1 && Array.isArray(found.sources) ? found : null;
  } catch {
    return null;
  }
}

// one item at a time, so each result can show as it comes. an item that fails does not stop the next
export async function bringOver(ids, told = () => {}, run = String(Date.now())) {
  const out = [];
  for (const id of ids) {
    let line = null;
    // one card is up, and a second copy that has to wait leaves it to the first
    if (makesShells(id)) showCard(run);
    try {
      const r = await tool(["apply", id, "--run", run], APPLY_MS);
      try { line = JSON.parse(r.stdout.trim().split("\n").pop()); } catch {}
      line ??= { item: id, state: "failed", why: "failed", message: r?.stderr?.includes("already running") ? "Something else is still being copied" : COULD_NOT, detail: (r?.stderr ?? "").trim().slice(-300) };
    } catch (e) {
      line = { item: id, state: "failed", why: "failed", message: COULD_NOT, detail: String(e?.message ?? e) };
    }
    if (["failed", "partly"].includes(line.state)) console.log("copying a setup:", JSON.stringify(line));
    out.push(line);
    told(line);
    if (line.state === "stopped") break;
  }
  return out;
}

export const amountOf = (sessions, terminals) => count(sessions, "session") + (terminals ? ` (${count(terminals, "terminal")})` : "");

const listOf = (names, all) => (names.length < all ? `${names.join(", ")} and ${all - names.length} more` : names.join(", "));

// the ready items of a source as the choices to offer: theme and font are one
export function choicesOf(source) {
  const ready = (kind) => source.items.find((i) => i.kind === kind && i.state === "ready");
  const out = [];
  const add = (kind, items, label) => out.push({ kind, ids: items.map((i) => i.id), chosen: items.some((i) => i.chosen), label });
  const sessions = ready("sessions");
  // Rex's can also be shown while they run there
  if (sessions?.ways?.includes("live")) add("live", [sessions], `${count(sessions.count, "session")}, still running in Rex`);
  if (sessions) out.push({ kind: "sessions", ids: [sessions.ways ? `${sessions.id}:copy` : sessions.id], chosen: sessions.chosen && !sessions.ways, sessions: sessions.left, terminals: sessions.terminals, label: `${amountOf(sessions.left, sessions.terminals)} as new shells` });
  const [theme, settings] = [ready("theme"), ready("settings")];
  if (theme || settings) {
    const font = settings && (settings.font || settings.font_size) ? [settings.font ?? "Font size", settings.font_size].filter(Boolean).join(" ") : null;
    add("look", [theme, settings].filter(Boolean), [theme && `Theme ${theme.names.join(" and ")}`, font, settings && !font && "Terminal settings"].filter(Boolean).join(", "));
  }
  const keys = ready("keys");
  if (keys) add("keys", [keys], count(keys.left, "shortcut") + (keys.skipped ? `, ${keys.skipped} left out` : ""));
  const machines = ready("machines");
  if (machines) add("machines", [machines], `${count(machines.left, "machine")}: ${listOf(machines.names, machines.count)}`);
  const plugins = ready("plugins");
  if (plugins) add("plugins", [plugins], `${count(plugins.left, "plugin")}: ${listOf(plugins.names, plugins.left)}`);
  return out;
}

// what went wrong, one line for each
export function troubles(lines) {
  return lines.flatMap((l) => {
    if (l.state !== "failed" && l.state !== "partly") return [];
    const each = [...(l.machines ?? []), ...(l.plugins ?? [])].filter((x) => x.state !== "done");
    if (each.length) return each.map((x) => (x.why === "needs-dactyl-core" ? `${x.name} needs dactyl-core. Use Add a machine over SSH` : `${x.name}: ${x.message}`));
    return [l.failed ? `${count(l.failed, "session")} could not be made` : l.message];
  });
}
