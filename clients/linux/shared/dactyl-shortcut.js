// the key bound to a command in the shown layout, spelled for a menu
import { keys, shared, setShared, appHome, readTextFile } from "herdr";
import { once } from "./dactyl-once.js";

const NAMES = { pageup: "PageUp", pagedown: "PageDown", escape: "Esc", enter: "Enter", space: "Space" };
const OURS = { "window.close": "dactyl-topbar.close_window", "pane.close": "dactyl-topbar.close_pane", "tab.close": "dactyl-topbar.close_tab", "space.rename": "dactyl-topbar.rename_session" };

function press(chord) {
  const parts = chord.endsWith("-") ? [...chord.slice(0, -1).split("-").filter(Boolean), "-"] : chord.split("-");
  return parts.map((w) => NAMES[w] ?? (w.length === 1 ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1))).join("+");
}

export const formatChord = (chord) => String(chord ?? "").split(" ").filter(Boolean).map(press).join(" then ");

// a key that opens a mod is stored with its arguments
function plain(action) {
  if (!String(action).startsWith("{")) return action;
  try {
    const { command, args } = JSON.parse(action);
    return command === "mod.open" ? `${command}:${args?.name}` : command === "tab.move" && args?.by ? `${command}:${args.by}` : action;
  } catch {
    return action;
  }
}

// each action with its chords, in the order they are listed
function chordsOf(bindings, layout) {
  const bound = new Map();
  for (const section of ["global", `layout:${layout}`]) {
    for (const b of bindings) if (b.section === section) bound.set(b.keys, plain(b.action));
  }
  const out = new Map();
  let at = 0;
  for (const [chord, action] of bound) {
    if (!out.has(action)) out.set(action, []);
    out.get(action).push({ chord, at: at++ });
  }
  return out;
}

const PREFERRED = "dactyl.keys.preset";

// a preset's keys are the ones named, though Dactyl's still work
export async function loadPreset() {
  let chords = [];
  try {
    chords = JSON.parse((await readTextFile(`${appHome()}/dactyl/keys-preset.json`)) ?? "{}").keys ?? [];
  } catch {}
  if (JSON.stringify(chords) !== JSON.stringify(shared(PREFERRED) ?? [])) setShared(PREFERRED, chords);
}

export const presetKeys = () => new Set(shared(PREFERRED) ?? []);

function chordFor(chords, command, args, first = presetKeys()) {
  const value = command === "pane.split" ? args?.direction : command === "mod.open" ? args?.name : command === "tab.move" ? args?.by : null;
  const wanted = new Set([value ? `${command}:${value}` : command, OURS[command]]);
  const found = [...wanted].flatMap((action) => chords.get(action) ?? []).sort((a, b) => a.at - b.at).map((x) => x.chord);
  return found.find((c) => first.has(c)) ?? found.find((c) => c.startsWith("ctrl-shift-")) ?? found[0] ?? "";
}

export const boundChord = (bindings, layout, command, args) => chordFor(chordsOf(bindings, layout), command, args);

const drawnChords = once(() => chordsOf(keys(), shared("layout")));

// a button's tooltip: its name, and the key that does the same
export function tip(name, command, args) {
  const key = command && shortcut(command, args);
  return key ? `${name} (${key})` : name;
}

export const shortcut = (command, args) => formatChord(chordFor(drawnChords(), command, args));
