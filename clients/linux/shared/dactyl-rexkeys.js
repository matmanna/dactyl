// the actions and keys of init.lua, as dactyl-lua sync-keys lists them, and running them
import { exec, run, focused, closeOverlay, notify, home, appHome, readTextFile, shared, setShared, checking } from "herdr";
import { openAsk } from "./dactyl-rexask.js";
import { repeat } from "./dactyl-repeat.js";
import { runtimeDir } from "./dactyl-desktop.js";
import { formatChord } from "./dactyl-shortcut.js";
import { openSettings } from "./dactyl-open-settings.js";
import { askClose, isClose } from "./dactyl-close.js";

export const RUN_KEY = "dactyl-topbar.rex_key-";
export const RUN_ACTION = "dactyl-topbar.rex_do-";
export const LISTED = "dactyl.rex.actions";
const TOLD = "dactyl.rex.told";
const TOLD_LACKING = "dactyl.rex.told.lacking";
const EMPTY = { actions: [], bindings: [], modes: [], lacking: [] };
// these also know a floating pane and the setting for closing the window
const ASKS = { "pane.close": "dactyl-topbar.close_pane", "tab.close": "dactyl-topbar.close_tab", "window.close": "dactyl-topbar.close_window" };
const POLL_MS = 2000;
// longer than any prompt an action shows by default, and as long as the window lets a program run
const LONGEST = 600000;

export function parseList(text) {
  try {
    const found = JSON.parse(text ?? "null");
    const list = (key) => (Array.isArray(found?.[key]) ? found[key].filter((x) => x && typeof x === "object") : []);
    return found ? { config: found.config ?? null, actions: list("actions"), bindings: list("bindings"), modes: list("modes"), lacking: list("lacking") } : EMPTY;
  } catch {
    return EMPTY;
  }
}

// where the palette says an action is. one with no category of its own has "Actions"
export const placeOf = (action) => (/^(actions)?$/i.test(action.category ?? "") ? "Actions" : action.category);

export const listed = () => shared(LISTED) ?? EMPTY;

export async function loadList() {
  const text = await readTextFile(`${appHome()}/dactyl/rex-actions.json`).catch(() => null);
  const next = parseList(text);
  if (JSON.stringify(next) !== JSON.stringify(listed())) setShared(LISTED, next);
  return next;
}

export async function lua(args, timeout = LONGEST) {
  let last = null;
  for (const command of [`${appHome()}/dactyl/lua/dactyl-lua`, "dactyl-lua", `${home()}/.local/bin/dactyl-lua`]) {
    try {
      return await exec(command, args, { timeout });
    } catch (e) {
      last = e;
    }
  }
  throw last;
}

// says once that a binding of init.lua did not get its key, and where to give it one
function tell(list) {
  const lost = list.bindings.filter((b) => b.taken).map((b) => b.id).sort();
  const known = shared(TOLD) ?? [];
  if (JSON.stringify(lost) === JSON.stringify(known)) return;
  setShared(TOLD, lost);
  const fresh = list.bindings.filter((b) => b.taken && !known.includes(b.id));
  if (!fresh.length) return;
  const one = fresh.length === 1;
  notify({
    title: one ? `${fresh[0].title} has no key` : `${fresh.length} actions have no key`,
    body: `${one ? `${formatChord(fresh[0].keys)} is` : "Their keys are"} already in use. Choose which gets it in the keyboard settings.`,
    level: "warning", timeout: 12000, action: { name: "dactyl-topbar.rex_keys" },
  });
}

// says once that a key of init.lua names an action the window does not have
function tellLacking({ lacking }) {
  const idOf = (b) => `${b.id} ${b.action}`;
  const now = lacking.map(idOf).sort();
  const known = shared(TOLD_LACKING) ?? [];
  if (JSON.stringify(now) === JSON.stringify(known)) return;
  setShared(TOLD_LACKING, now);
  const fresh = lacking.filter((b) => !known.includes(idOf(b)));
  if (!fresh.length) return;
  const chord = (b) => formatChord(b.keys) + (b.mode ? ` in ${b.mode}` : "");
  const more = fresh.length - 2;
  notify({
    title: fresh.length === 1 ? `${chord(fresh[0])} does nothing` : `${fresh.length} keys do nothing`,
    body: fresh.length === 1 ? `${fresh[0].managed ? `The plugin ${fresh[0].managed}` : "Your Lua configuration"} binds it to ${fresh[0].action}, which Dactyl does not have.`
      : `Dactyl does not have ${fresh.slice(0, 2).map((b) => `${b.action} (${chord(b)})`).join(more > 0 ? ", " : " or ")}${more > 0 ? ` and ${more} more` : ""}. "rex config check" lists them.`,
    level: "warning", timeout: 12000,
  });
}

export const setLayer = (layer, state, cx) => cx.spawn(async () => {
  const r = await lua(["layer", layer.session, layer.id, state], 20000).catch((e) => ({ code: 1, stderr: String(e?.message ?? e) }));
  if (r.code !== 0) notify({ title: "Floating pane", body: said(r).split("\n")[0], level: "error" });
});

const said = (r) => (r.stderr || r.stdout || "").trim().replace(/^Error: /, "") || `It stopped with code ${r.code}`;

// shows the key panel in a mode, in place of one that is open
export function enterMode(name, once) {
  leaveMode();
  setShared("dactyl.leader.start", { mode: name, once: Boolean(once), at: Date.now() });
  run("mod.open", { name: "dactyl-leader" });
}

export function leaveMode() {
  const open = shared("dactyl.leader.open");
  if (open) closeOverlay(open);
  setShared("dactyl.leader.open", null);
}

export class RexActions {
  constructor() {
    this.busy = new Set();
  }

  // init.lua is read again when it changes, and after `config reload` for the files it loads
  watch(cx) {
    if (checking()) return;
    cx.spawn(async (cx) => {
      const reloads = `${await runtimeDir().catch(() => "")}/dactyl-plugins/reload.json`;
      const places = [`${home()}/.config/dactyl/init.lua`, `${home()}/.config/rex/init.lua`];
      const read = async () => {
        const files = [reloads, ...new Set([listed().config, ...places].filter(Boolean))];
        return JSON.stringify(await Promise.all(files.map((f) => readTextFile(f).catch(() => null))));
      };
      let seen = null;
      repeat(cx, POLL_MS, async (cx) => {
        const now = await read();
        if (now === seen) return;
        try { await lua(["sync-keys"], 20000); } catch {}
        const list = await loadList();
        tell(list);
        tellLacking(list);
        seen = await read();
        cx.notify();
      });
    });
  }

  // true when the command was one of these
  run(command, cx) {
    const mode = /^rex_mode-(once|stay)-(.+)$/.exec(command);
    if (mode) enterMode(mode[2], mode[1] === "once");
    else if (command === "rex_mode_exit") leaveMode();
    else if (command === "rex_keys") openSettings("keyboard");
    else if (command.startsWith("rex_ask-")) cx.spawn(async () => openAsk(command.slice(8)));
    else if (command.startsWith("rex_key-")) this.press(command.slice(8), cx);
    else if (command.startsWith("rex_do-")) this.start(["do", command.slice(7), "--origin", "palette"], this.titleOf(command.slice(7)), command, cx);
    else return false;
    return true;
  }

  titleOf(name) {
    return listed().actions.find((a) => a.name === name)?.title ?? name;
  }

  press(id, cx) {
    const entry = listed().bindings.find((b) => b.id === id);
    if (entry?.action === "client.mode.enter") return void enterMode(entry.args.name, entry.args.once);
    if (entry?.action?.startsWith("client.mode.exit")) return void leaveMode();
    if (entry?.run) {
      const [name, args] = entry.run;
      if (ASKS[name]) run(ASKS[name]);
      else if (name === "space.rename" && args?.name === undefined) run("dactyl-topbar.rename_session");
      else if (isClose(name)) askClose(name, args);
      else run(name, args);
      return;
    }
    this.start(["do", "--key", id], entry?.title ?? id, id, cx);
  }

  start(args, title, id, cx) {
    // a held key would start it again before it has ended
    if (this.busy.has(id)) return;
    this.busy.add(id);
    const at = focused()?.terminal;
    cx.spawn(async () => {
      try {
        const r = await lua([...args, "--window", ...(at ? ["--block", `block:${at}`] : [])]);
        if (r.code !== 0) notify({ title, body: said(r).split("\n")[0], level: "error" });
      } catch {
        notify({ title, body: "dactyl-lua was not found. Run the Dactyl installer again.", level: "error" });
      } finally {
        this.busy.delete(id);
      }
    });
  }
}
