// the plugins `dactyl plugin` manages, and what the settings page says about one
import { shared, setShared, checking } from "herdr";
import { dactyl } from "./dactyl-cli.js";
import { onCore, loadBlocks } from "./dactyl-blockopen.js";

const KEY = "dactyl.plugins";
// a clone from a slow network, and the limit the command itself has
const FETCH_MS = 150000;

// null before the first read, and in a herdr-core window
export const plugins = () => shared(KEY) ?? null;

export const lastLine = (r) => ((r.stderr || r.stdout).trim().split("\n").pop() || `exited with ${r.code}`).replace(/^(dactyl|rex|Error): /, "");

// a command that ends in an error can still have printed what it found
async function ask(args, timeout = 60000) {
  const r = await dactyl(["plugin", ...args], { timeout });
  try {
    const found = JSON.parse(r.stdout);
    if (found && typeof found === "object") return found;
  } catch {}
  throw new Error(lastLine(r));
}

export async function loadPlugins() {
  if (checking()) return false;
  let next;
  try {
    next = (await onCore()) ? await ask(["list", "--json"]) : null;
  } catch {
    return false;
  }
  if (next && !Array.isArray(next.plugins)) return false;
  if (JSON.stringify(next) === JSON.stringify(plugins())) return false;
  setShared(KEY, next);
  return true;
}

const changed = async (work) => {
  try { return await work(); } finally { await Promise.all([loadPlugins(), loadBlocks()]); }
};

async function plain(args) {
  const r = await dactyl(["plugin", ...args], { timeout: 60000 });
  if (r.code !== 0) throw new Error(lastLine(r));
}

export const lookAt = (link, commit) => ask(["check", link, ...(commit ? ["--commit", commit] : []), "--json"], FETCH_MS);
export const addPlugin = (link, commit, on = true) => changed(() => ask(["add", link, "--commit", commit, on ? "--yes" : "--off", "--json"], FETCH_MS));
export const newerOf = (name) => ask(["update", name, "--check", "--json"], FETCH_MS);
export const updatePlugin = (name, commit) => changed(() => ask(["update", name, "--commit", commit, "--yes", "--json"], FETCH_MS));
export const turnPlugin = (name, on) => changed(() => ask([on ? "enable" : "disable", name, "--json"]));
export const setOptions = (name, text) => changed(() => plain(["options", name, text]));
export const removePlugin = (name) => changed(() => plain(["remove", name]));

export const short = (commit) => (commit ?? "").slice(0, 7);

const list = (things, key) => things.map((x) => x[key]).join(", ");

// [title, what] for everything a person should know before a plugin is added, in the order it matters
export function sayings(found) {
  const out = [];
  const say = (title, what) => { if (what) out.push([title, what]); };
  const gone = (found.programs ?? []).filter((p) => !p.installed);
  if (found.needs) say(found.needs, "It cannot load until one is installed");
  if (found.mac_only?.length) say("Made for macOS only", `Uses ${found.mac_only.join(", ")}`);
  say("Commands", list(found.actions ?? [], "title"));
  say("Blocks", list(found.blocks ?? [], "title"));
  say("Keys it asks for", list(found.keys ?? [], "key"));
  say("Runs", list(found.programs ?? [], "name"));
  say("Not installed on this computer", list(gone, "name"));
  for (const m of found.missing ?? []) say(`Dactyl does not have ${m.call}`, m.actions?.length ? `Will not fully work: ${m.actions.join(", ")}` : "Parts of the plugin may not work");
  say("Work in part", (found.partial ?? []).join(", "));
  say("Has a build step that Dactyl does not run", (found.build ?? []).join(", "));
  if (found.scanned === false) say("Not scanned", "The programs it runs and the calls it needs are not known");
  return out;
}

// what the notice after adding says
export function newsOf(added) {
  const parts = [];
  const say = (title, things, key) => { if (things?.length) parts.push(`${title}: ${list(things, key)}`); };
  say("Commands", added?.actions, "title");
  say("Blocks", added?.blocks, "title");
  say("Keys it asks for", added?.keys, "key");
  return parts.join(". ");
}
