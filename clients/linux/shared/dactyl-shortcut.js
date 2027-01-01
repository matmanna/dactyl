// the key bound to a command in the shown layout, spelled for a menu
import { keys, shared } from "herdr";

const NAMES = { pageup: "PageUp", pagedown: "PageDown", escape: "Esc", enter: "Enter", space: "Space" };
const OURS = { "window.close": "dactyl-topbar.close_window", "pane.close": "dactyl-topbar.close_pane", "tab.close": "dactyl-topbar.close_tab" };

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

export function boundChord(bindings, layout, command, args) {
  const bound = new Map();
  for (const section of ["global", `layout:${layout}`]) {
    for (const b of bindings) if (b.section === section) bound.set(b.keys, plain(b.action));
  }
  const value = command === "pane.split" ? args?.direction : command === "mod.open" ? args?.name : command === "tab.move" ? args?.by : null;
  const wanted = new Set([value ? `${command}:${value}` : command, OURS[command]]);
  const found = [...bound].filter(([, action]) => wanted.has(action)).map(([chord]) => chord);
  return found.find((c) => c.startsWith("ctrl-shift-")) ?? found[0] ?? "";
}

// a button's tooltip: its name, and the key that does the same
export function tip(name, command, args) {
  const key = command && shortcut(command, args);
  return key ? `${name} (${key})` : name;
}

export const shortcut = (command, args) => formatChord(boundChord(keys(), shared("layout"), command, args));
