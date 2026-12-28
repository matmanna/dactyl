// the actions and keys of init.lua, as dactyl-lua sync-keys lists them, and running them
import { exec, run, focused, closeOverlay, notify, home, appHome, readTextFile, shared, setShared, checking } from "herdr";
import { openAsk } from "./dactyl-rexask.js";
import { repeat } from "./dactyl-repeat.js";
import { formatChord } from "./dactyl-shortcut.js";
import { openSettings } from "./dactyl-open-settings.js";

export const RUN_KEY = "dactyl-topbar.rex_key-";
export const RUN_ACTION = "dactyl-topbar.rex_do-";
export const LISTED = "dactyl.rex.actions";
const TOLD = "dactyl.rex.told";
const EMPTY = { actions: [], bindings: [], modes: [] };
const POLL_MS = 2000;
// longer than any prompt an action shows by default, and as long as the window lets a program run
const LONGEST = 600000;

export function parseList(text) {
  try {
    const found = JSON.parse(text ?? "null");
    const list = (key) => (Array.isArray(found?.[key]) ? found[key].filter((x) => x && typeof x === "object") : []);
    return found ? { config: found.config ?? null, actions: list("actions"), bindings: list("bindings"), modes: list("modes") } : EMPTY;
  } catch {
    return EMPTY;
  }
}

// where the palette says an action is. one with no category of its own has "Actions"
export const placeOf = (action) => (/^(actions)?$/i.test(action.category ?? "") ? "actions" : `actions / ${action.category}`);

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
      const r = await exec("sh", ["-c", 'printf %s "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"'], { timeout: 5000 }).catch(() => null);
      const reloads = `${r?.stdout}/dactyl-plugins/reload.json`;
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
        tell(await loadList());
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
    if (entry?.run) return void run(entry.run[0], entry.run[1]);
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
