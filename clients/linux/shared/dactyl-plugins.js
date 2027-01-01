// the plugins `dactyl plugin` manages, and what the settings page says about one
import { shared, setShared, checking } from "herdr";
import { dactyl, onCore } from "./dactyl-command.js";
import { loadBlocks } from "./dactyl-blockopen.js";

const KEY = "dactyl.plugins";
// a clone from a slow network, and the limit the command itself has
const FETCH_MS = 150000;

// null before the first read, and in a herdr-core window
export const plugins = () => shared(KEY) ?? null;

// why the last read of the list failed
const UNREAD = "dactyl.plugins.unread";
export const unread = () => shared(UNREAD) ?? null;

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
  let why = null;
  try {
    next = (await onCore()) ? await ask(["list", "--json"]) : null;
    if (next && !Array.isArray(next.plugins)) throw new Error("the list has no plugins in it");
  } catch (e) {
    why = String(e?.message ?? e);
  }
  const news = why !== unread();
  if (news) setShared(UNREAD, why);
  if (why) return news;
  if (JSON.stringify(next) === JSON.stringify(plugins())) return news;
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
export const infoOf = (name) => ask(["info", name, "--json"]);
export const newerOf = (name) => ask(["update", name, "--check", "--json"], FETCH_MS);
export const updatePlugin = (name, commit) => changed(() => ask(["update", name, "--commit", commit, "--yes", "--json"], FETCH_MS));
export const turnPlugin = (name, on) => changed(() => ask([on ? "enable" : "disable", name, "--json"]));
export const setOptions = (name, text) => changed(() => plain(["options", name, text]));
export const removePlugin = (name) => changed(() => plain(["remove", name]));

export const short = (commit) => (commit ?? "").slice(0, 7);

const list = (things, key) => things.map((x) => x[key]).join(", ");

const and = (words) => (words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`);

// a reason from the command line is lowercase, and a name at its start keeps its spelling
export const sentence = (text) => String(text).replace(/(^|\. )([a-z])(?=[a-z']*(?:[ ,]|$))/g, (_m, a, b) => a + b.toUpperCase());

export const needsText = (programs) => {
  const gone = (programs ?? []).filter((p) => !p.installed).map((p) => p.name);
  return gone.length ? `Needs ${and(gone)}, which ${gone.length > 1 ? "are" : "is"} not installed` : "";
};

// { title, note, readme } for each thing that keeps a plugin from working here, the worst first
export function problems(found) {
  const out = [];
  const say = (title, note, more) => { if (title) out.push({ title, note, ...more }); };
  say(found.needs, "It cannot load until one is installed");
  if (found.mac_only?.length) say("Made for macOS only", `Uses ${found.mac_only.join(", ")}`);
  const missing = found.missing ?? [];
  const title = new Map([...(found.actions ?? []).map((a) => [a.name, a.title]), ...(found.blocks ?? []).map((b) => [b.flavor, b.title])]);
  const hit = [...new Set(missing.flatMap((m) => [...(m.actions ?? []), ...(m.blocks ?? [])]).map((name) => title.get(name) ?? name))];
  const rest = missing.some((m) => !m.actions?.length && !m.blocks?.length);
  if (missing.length) say(hit.length ? `May not work: ${hit.join(", ")}${rest ? ", and other parts" : ""}` : "Parts of it may not work", "Uses a Rex feature Dactyl does not have");
  say(needsText(found.programs), undefined, { readme: true });
  if (found.build?.length) say("May need to be built first", `Has ${found.build.join(", ")}. Add it with dactyl plugin add in a terminal to give the command its readme names`);
  return out;
}

export function adds(found) {
  const out = [];
  const say = (id, title, things, key, end = "") => { if (things?.length) out.push({ id, title, note: list(things, key) + end }); };
  say("actions", "Commands", found.actions, "title");
  say("blocks", "Blocks", found.blocks, "title");
  say("keys", "Keys it asks for", found.keys, "key");
  say("programs", "Programs named in its source", (found.programs ?? []).filter((p) => !p.unnamed), "name", ". It may run others");
  return out;
}

// how to use a plugin that is on. chord is one of its keys that works
export function usage(p, chord) {
  const titles = (p.actions ?? []).map((a) => a.title.replace(/(\.\.\.|\u2026)$/, ""));
  const heads = new Set(titles.map((t) => t.split(":")[0]));
  const word = titles.length ? `earch ${heads.size === 1 ? [...heads][0] : titles[0]} in the palette` : "";
  if (chord) return word ? `${chord}, or s${word}` : chord;
  if (word) return `S${word}`;
  return p.blocks?.length ? `Open ${p.blocks[0].title} from the block list` : "";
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
