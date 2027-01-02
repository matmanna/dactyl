// the block types `dactyl block types --json` lists, shaped for menus
import { fieldsOf } from "./dactyl-blockform.js";

const SHELL = "com.superlogical.terminal.shell";
const UNAVAILABLE = {
  plugin_crashed: ["Crashed", "Its plugin crashed. Try again in a few seconds."],
  plugin_failed: ["Stopped", "Its plugin kept crashing and was stopped."],
  ui_unsupported: ["Not supported", "It draws in a way a terminal pane cannot show."],
  plugin_disabled: ["Turned off", "Its plugin is turned off in init.lua."],
};

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const quoted = (s) => `'${s.replace(/'/g, "'\\''")}'`;
const named = (flavor) => flavor.split(".").pop().replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

// null when the text is not the list, so a failed read keeps what was shown before
export function parseBlocks(text) {
  let doc;
  try { doc = JSON.parse(text); } catch { return null; }
  if (!Array.isArray(doc?.block_types)) return null;
  const schemas = new Map();
  for (const c of Array.isArray(doc.creators) ? doc.creators : []) {
    for (const f of c?.flavors ?? []) if (isObject(f.options_schema)) schemas.set(f.flavor, f.options_schema);
  }
  const out = [];
  for (const t of doc.block_types) {
    if (!t || typeof t.flavor !== "string" || !t.flavor || t.flavor === SHELL) continue;
    const schema = schemas.get(t.flavor) ?? (isObject(t.options_schema) ? t.options_schema : null);
    const options = {};
    const needs = [];
    for (const name of Array.isArray(schema?.required) ? schema.required : []) {
      const fallback = schema.properties?.[name]?.default;
      if (fallback === undefined) needs.push(String(name));
      else options[name] = fallback;
    }
    const state = String(t.state ?? "available");
    out.push({
      flavor: t.flavor,
      title: typeof t.title === "string" && t.title.trim() && t.title !== t.flavor ? t.title.trim() : named(t.flavor),
      about: typeof t.description === "string" ? t.description : "",
      plugin: typeof t.plugin === "string" ? t.plugin : "",
      managed: typeof t.managed === "string" ? t.managed : "",
      reason: state === "available" ? null : state.replace(/^unavailable:\s*/, ""),
      options,
      needs,
      fields: fieldsOf(schema),
      settings: fieldsOf(t.settings_schema),
    });
  }
  return out;
}

export const shortReason = (block) => (block.reason ? UNAVAILABLE[block.reason]?.[0] ?? "Unavailable" : "");

const RESTARTS = ["plugin_failed", "plugin_crashed"];
export const restartable = (block) => Boolean(block.plugin) && RESTARTS.includes(block.reason);
export const restartArgs = (block) => ["api", "call", "server.plugin_restart", JSON.stringify({ name: block.plugin })];

// the list was old: the plugin had stopped by the time the block was asked for
export function stoppedSince(block, error) {
  const reason = /unavailable: (plugin_crashed|plugin_failed)\b/.exec(error ?? "")?.[1];
  if (!block.plugin || !reason) return null;
  return { title: `${block.title} did not open`, body: `${reason === "plugin_failed" ? "Its plugin was stopped" : "Its plugin crashed"}. Click to restart it and open it.` };
}

// the toast for a block that cannot be opened or restarted from the window, or null
export function refusal(block) {
  if (!block.reason || restartable(block)) return null;
  return { title: `${block.title} is unavailable`, body: UNAVAILABLE[block.reason]?.[1] ?? "It cannot be opened right now." };
}

// what is wrong with init.lua, from `dactyl config check --json`: one line and the file
export function parseProblem(text) {
  let doc;
  try { doc = JSON.parse(text); } catch { return null; }
  const issue = Array.isArray(doc?.issues) ? doc.issues.find((i) => i?.level === "error") : null;
  if (!issue || typeof doc.path !== "string") return null;
  const file = doc.path.split("/").pop();
  const said = String(issue.text ?? "").split("\n")[0].replace(/(?:[^\s:]*\/)+(?=[^\s/:]+\.lua)/g, "");
  return { file, path: doc.path, line: /^[^\s:]+\.lua:\d+/.test(said) ? said : `${issue.at}: ${said}` };
}

export const editorArgs = (problem) => ({ name: problem.file, argv: ["sh", "-c", 'exec ${VISUAL:-${EDITOR:-vi}} "$1"', "sh", problem.path] });

const ROWS = 5;

// a menu's Blocks group: nothing when there are none, and a way to the rest when there are many
export function blockRows(list, problem, head = "Blocks") {
  const shown = list.length > ROWS ? list.slice(0, ROWS - 1) : list;
  const rows = shown.map((block) => ({ block, label: restartable(block) ? `Restart ${block.title}` : block.title, note: shortReason(block), head: "" }));
  if (shown.length < list.length) rows.push({ block: null, label: "More blocks...", note: String(list.length - shown.length), head: "" });
  if (problem) rows.push({ block: null, problem, label: `${problem.file} has an error`, note: "", head: "" });
  if (rows.length) rows[0].head = head;
  return rows;
}

export function printArgs(block, options = block.options) {
  const json = Object.keys(options).length ? [JSON.stringify(options)] : [];
  return ["block", "new", block.flavor, ...json, "--print"];
}

export const PLACES = [["right", "Split right"], ["down", "Split down"], ["tab", "New tab"]];

// where a block goes: beside the pane asked for, else the shown tab's focused one. none for a session of its own
export function targetFor(panes, spaces, { pane: wanted, space: inSpace, place } = {}) {
  if (place === "session") return { space: null, pane: null };
  const asked = panes.find((p) => p.pane === wanted);
  const space = spaces.find((s) => (inSpace ? s.id === inSpace : asked ? s.tabs?.some((t) => t.id === asked.tab) : s.active)) ?? null;
  const tab = asked?.tab ?? space?.tabs?.find((t) => t.active)?.id;
  const mine = panes.filter((p) => p.tab === tab);
  return { space, pane: asked ?? mine.find((p) => p.focused) ?? mine[0] ?? null };
}

// the key for a new session makes it on the machine in view
export const keyIsHere = (spaces) => !spaces.find((s) => s.active)?.machine;

// the window runs what it puts in a tab or a session through the login shell, whose startup files can take the
// terminal over, so dactyl starts those itself. null for a split, which the window starts without a shell
export function directArgs(place, argv, { space, pane }, folder) {
  if (place !== "session" && space && place !== "tab" && pane) return null;
  const where = place === "session" || !space ? ["session", "new", "--unnamed"] : ["window", "new", "-s", space.id];
  return [...where, "--shell", "none", "--cwd", pane?.cwd || folder, "--focus", "--", ...argv];
}

// the window starts the terminal itself, so it never has to take in a layout written by someone else
export function placeCommand(place, argv, { space, pane }) {
  // without a machine the window uses the one in view, and blocks run on this one
  if (place === "session") return ["space.new", { machine: "", argv }];
  if (!space) return ["space.new", { argv }];
  if (place === "tab" || !pane) return ["tab.new", { space: space.id, argv }];
  return ["pane.split", { direction: place, pane: pane.pane, argv }];
}
