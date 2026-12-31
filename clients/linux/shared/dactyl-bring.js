// what a Herdr, Rex or Ghostty setup on this computer has, and copying it: setup/bring-over.py find and apply
import { exec, appHome, readTextFile } from "herdr";

const FIND_MS = 20000;
const APPLY_MS = 600000;

const COULD_NOT = "This could not be copied";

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
export async function bringOver(ids, told = () => {}) {
  const out = [];
  for (const id of ids) {
    let line = null;
    try {
      const r = await tool(["apply", id], APPLY_MS);
      try { line = JSON.parse(r.stdout.trim().split("\n").pop()); } catch {}
      line ??= { item: id, state: "failed", why: "failed", message: r?.stderr?.includes("already running") ? "Something else is still being copied" : COULD_NOT, detail: (r?.stderr ?? "").trim().slice(-300) };
    } catch (e) {
      line = { item: id, state: "failed", why: "failed", message: COULD_NOT, detail: String(e?.message ?? e) };
    }
    if (["failed", "partly"].includes(line.state)) console.log("copying a setup:", JSON.stringify(line));
    out.push(line);
    told(line);
  }
  return out;
}

const listOf = (names, all) => (names.length < all ? `${names.join(", ")} and ${all - names.length} more` : names.join(", "));

// the ready items of a source as the choices to offer: theme and font are one
export function choicesOf(source) {
  const ready = (kind) => source.items.find((i) => i.kind === kind && i.state === "ready");
  const out = [];
  const add = (kind, items, label) => out.push({ kind, ids: items.map((i) => i.id), chosen: items.some((i) => i.chosen), label });
  const sessions = ready("sessions");
  // Rex's can also be shown while they run there
  if (sessions?.ways?.includes("live")) add("live", [sessions], `${count(sessions.count, "session")}, still running in Rex`);
  if (sessions) out.push({ kind: "sessions", ids: [sessions.ways ? `${sessions.id}:copy` : sessions.id], chosen: sessions.chosen && !sessions.ways, label: `${count(sessions.left, "session")} as new shells` });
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
