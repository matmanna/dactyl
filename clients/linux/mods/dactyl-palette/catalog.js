// other words people type for the same thing; an entry lists topics, and entries
// from other mods get a topic when their own text contains one of its words
export const SYNONYMS = {
  size: ["font size", "text size", "zoom", "scale", "bigger", "smaller"],
  font: ["font", "typeface", "typography"],
  theme: ["theme", "colour", "color", "colours", "colors", "skin"],
  appearance: ["appearance", "dark", "light", "dark mode", "light mode", "night"],
  privacy: ["telemetry", "privacy", "usage data", "analytics", "tracking"],
  resume: ["resume", "restart", "relaunch", "restore", "reload"],
  alerts: ["notifications", "notification", "toast", "alerts", "sound", "bell"],
  motion: ["reduce motion", "motion", "animation", "animations", "bounce", "blink"],
  session: ["session", "space", "workspace", "project"],
  machine: ["machine", "host", "remote", "ssh", "device", "computer"],
  settings: ["settings", "preferences", "options", "config"],
  update: ["update", "upgrade", "version"],
  keys: ["keys", "shortcuts", "keybindings", "hotkeys"],
  close: ["close", "kill", "end"],
  quit: ["quit", "exit"],
  split: ["split", "divide", "side by side"],
  sidebar: ["sidebar", "side panel", "rail"],
  layout: ["layout", "arrangement"],
  core: ["core", "backend", "herdr-core", "dactyl-core"],
  scroll: ["scroll", "scrollback", "history"],
  clipboard: ["clipboard", "copy", "paste"],
};

export function aliasesFor(topics = [], words = []) {
  const out = [];
  for (const t of topics) out.push(...(SYNONYMS[t] ?? []));
  for (const w of words) {
    const word = String(w ?? "").toLowerCase().trim();
    if (word) out.push(word);
  }
  return [...new Set(out)];
}

export function topicsIn(text) {
  const t = ` ${String(text).toLowerCase().replace(/[^a-z0-9]+/g, " ")} `;
  return Object.keys(SYNONYMS).filter((k) => SYNONYMS[k].some((w) => t.includes(` ${w.replace(/[^a-z0-9]+/g, " ")} `)));
}

// [command, args, title, where, topics, extra words (comma separated)]
// a seventh item lowers or raises an entry against others that match equally well
export const COMMANDS = [
  ["tab.new", {}, "New tab", "tab", [], "terminal, agent"],
  ["tab.rename", {}, "Rename tab", "tab", [], "name"],
  ["tab.close", {}, "Close tab", "tab", ["close"], ""],
  ["tab.next", {}, "Next tab", "tab", [], ""],
  ["tab.prev", {}, "Previous tab", "tab", [], ""],
  ["tab.move", { by: -1 }, "Move tab left", "tab", [], "reorder"],
  ["tab.move", { by: 1 }, "Move tab right", "tab", [], "reorder"],
  ["tab.settle", {}, "Put tab away", "tab", [], "hide, settle, archive"],
  ["pane.split", { direction: "right" }, "Split pane right", "pane", ["split"], "vertical"],
  ["pane.split", { direction: "down" }, "Split pane down", "pane", ["split"], "horizontal"],
  ["pane.close", {}, "Close pane", "pane", ["close"], ""],
  ["pane.zoom", {}, "Zoom pane", "pane", [], "maximize, fullscreen, focus mode"],
  ["pane.rename", {}, "Rename pane", "pane", [], "name"],
  ...["left", "right", "up", "down"].map((d) => ["pane.go", { direction: d }, `Focus pane ${d}`, "pane", [], "move, go"]),
  ...["left", "right", "up", "down"].map((d) => ["pane.swap", { direction: d }, `Swap pane ${d}`, "pane", [], "move"]),
  ["space.new", {}, "New session", "session", ["session"], ""],
  ["space.rename", {}, "Rename session", "session", ["session"], "name"],
  ["space.close", {}, "Close session", "session", ["session", "close"], ""],
  ["space.next", {}, "Next session", "session", ["session"], ""],
  ["space.prev", {}, "Previous session", "session", ["session"], ""],
  ["terminal.open", {}, "New terminal", "terminal", [], "shell"],
  ["terminal.copy", {}, "Copy selection", "terminal", ["clipboard"], ""],
  ["terminal.paste", {}, "Paste", "terminal", ["clipboard"], ""],
  ["terminal.search", {}, "Search terminal", "terminal", ["scroll"], "find"],
  ["terminal.select_all", {}, "Select all", "terminal", [], ""],
  ["terminal.clear_selection", {}, "Clear selection", "terminal", [], ""],
  ["terminal.scroll", { to: "top" }, "Scroll to top", "terminal", ["scroll"], ""],
  ["terminal.scroll", { to: "bottom" }, "Scroll to bottom", "terminal", ["scroll"], ""],
  ["agent.next", {}, "Next agent", "agent", [], ""],
  ["agent.prev", {}, "Previous agent", "agent", [], ""],
  ["layout.switch", {}, "Next layout", "layout", ["layout"], ""],
  ["layout.reset", {}, "Reset layout", "layout", ["layout"], "default"],
  ["layout.clone", {}, "Duplicate layout", "layout", ["layout"], "clone, copy"],
  ["window.minimize", {}, "Minimize window", "window", [], ""],
  ["window.maximize", {}, "Maximize window", "window", [], "fullscreen"],
  ["window.close", {}, "Close window", "window", ["quit"], ""],
  ["app.settings", {}, "Open settings", "app", ["settings"], ""],
  ["app.settings", { section: "look" }, "Settings: look", "app", ["settings", "theme", "font"], "", -20],
  ["app.settings", { section: "machines" }, "Settings: machines", "app", ["settings", "machine"], "", -20],
  ["app.settings", { section: "alerts" }, "Settings: alerts", "app", ["settings", "alerts"], "", -20],
  ["app.settings", { section: "updates" }, "Settings: updates", "app", ["settings", "update"], "", -20],
  ["app.settings", { section: "privacy" }, "Settings: privacy", "app", ["settings", "privacy"], "", -20],
  ["app.help", {}, "Keys", "app", ["keys"], "help"],
  ["app.zoom_in", {}, "Zoom in", "app", ["size"], ""],
  ["app.zoom_out", {}, "Zoom out", "app", ["size"], ""],
  ["app.zoom_reset", {}, "Reset zoom", "app", ["size"], ""],
  ["app.restart", {}, "Restart Dactyl", "app", ["resume"], ""],
  ["app.check_updates", {}, "Check for updates", "app", ["update"], ""],
  ["app.download_update", {}, "Download update", "app", ["update"], ""],
  ["app.update", {}, "Restart to update", "app", ["update", "resume"], ""],
  ["app.update_core", {}, "Update core", "app", ["update", "core"], ""],
  ["app.whats_new", {}, "What's new", "app", ["update"], "release notes, changes"],
  ["mod.open", { name: "dactyl-welcome" }, "Welcome: look and layout", "app", [], "intro, onboarding, customize, sidebar, tab bar"],
  ["app.feedback", {}, "Send feedback to Herdr", "app", [], "report, bug"],
  ["app.reset", {}, "Reset to the default screen", "app", [], "escape hatch, broken"],
  ["mod.open", { name: "dactyl-device-switcher" }, "Switch session or machine", "machines", ["machine", "session"], ""],
  ["mod.open", { name: "machine-add" }, "Add remote host", "machines", ["machine"], ""],
  ["mod.open", { name: "dactyl-pane-menu" }, "Pane menu", "pane", [], ""],
];

// commands that need a target, are covered by other entries, or do nothing on linux
export const HIDDEN = new Set([
  "space.move", "space.select", "tab.select", "tab.unsettle", "pane.focus", "pane.resize", "terminal.keep",
  "terminal.park", "terminal.kill", "terminal.show", "terminal.peek", "terminal.pin", "terminal.select",
  "terminal.adjust_selection", "terminal.send_key", "terminal.right_click", "terminal.paste_image",
  "agent.focus", "agent.select", "layout.set", "layout.toggle", "layout.show", "layout.hide", "layout.resize",
  "layout.select", "mod.open", "mod.clone", "overlay.close", "app.palette", "app.theme",
  "app.welcome", "app.quit", "app.hide", "app.hide_others", "app.show_all",
]);

const steps = (from, to, by) => {
  const out = [];
  for (let v = from; v <= to + 1e-9; v += by) out.push(Math.round(v * 100) / 100);
  return out;
};
const percent = (v) => `${Math.round(v * 100)}%`;

// settings.json keys, limits and defaults as the app's own settings screen and AGENTS.md give them
// kind toggle: off is the value written for "off"; unset: remove the key instead of writing that value
export const SETTINGS = [
  { key: "zoom", title: "Zoom", where: "look", kind: "choice", def: 1, values: steps(0.5, 2, 0.1), label: percent, topics: ["size"] },
  { key: "font_size", title: "Terminal font size", where: "look", kind: "choice", values: steps(8, 32, 1), topics: ["size", "font"] },
  { key: "font", title: "Terminal font", where: "look", kind: "font", def: "JetBrains Mono", topics: ["font"], words: "family, monospace" },
  { key: "ui_font", title: "Interface font", where: "look", kind: "font", def: "Geist", topics: ["font"], words: "family, ui" },
  { key: "font_weight", title: "Terminal font weight", where: "look", kind: "choice", def: 500, values: steps(100, 900, 100), topics: ["font"], words: "bold, thin" },
  { key: "font_ligatures", title: "Font ligatures", where: "look", kind: "toggle", def: false, topics: ["font"], words: "" },
  { key: "appearance", title: "Appearance", where: "look", kind: "choice", def: null, values: [null, "light", "dark"], label: (v) => (v === null ? "Match system" : v === "light" ? "Light" : "Dark"), unset: null, topics: ["appearance", "theme"] },
  { key: "terminal_line_height", title: "Terminal line height", where: "terminal", kind: "choice", def: 1, values: steps(0.8, 2, 0.1), label: percent, topics: [], words: "spacing, row height" },
  { key: "terminal_cell_width", title: "Terminal cell width", where: "terminal", kind: "choice", def: 1, values: steps(0.8, 2, 0.05), label: percent, topics: [], words: "spacing, letter spacing, column width" },
  { key: "terminal_scroll_speed", title: "Terminal scroll speed", where: "terminal", kind: "choice", def: 1, values: [0.1, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 5], label: percent, topics: ["scroll"], words: "wheel, trackpad" },
  { key: "terminal_rtl", title: "Right-to-left text", where: "terminal", kind: "toggle", def: false, topics: [], words: "rtl, arabic, hebrew, bidi" },
  { key: "pane_scrollbars", title: "Pane scrollbars", where: "terminal", kind: "toggle", def: true, topics: ["scroll"], words: "" },
  { key: "minimum_contrast", title: "Minimum text contrast", where: "terminal", kind: "choice", def: 1, values: [1, 1.6, 3, 4.5, 7], topics: [], words: "readability, accessibility" },
  { key: "sounds.enabled", title: "Alert sounds", where: "alerts", kind: "toggle", def: true, topics: ["alerts"], words: "mute, audio" },
  { key: "updates", title: "App updates", where: "updates", kind: "choice", def: "auto", values: ["auto", "notify", "off"], label: (v) => ({ auto: "Automatic", notify: "Notify only", off: "Off" })[v], unset: "auto", topics: ["update"] },
  { key: "telemetry", title: "Herdr usage data", where: "privacy", kind: "toggle", def: true, unset: true, topics: ["privacy"], words: "share, anonymous" },
];

export const same = (a, b) => (typeof a === "number" && typeof b === "number" ? Math.abs(a - b) < 1e-4 : a === b);

export function readSetting(person, key) {
  let v = person;
  for (const part of key.split(".")) v = v && typeof v === "object" ? v[part] : undefined;
  return v;
}

// changes person in place; a value equal to spec.unset removes the key
export function writeSetting(person, spec, value) {
  const parts = spec.key.split(".");
  let at = person;
  for (const part of parts.slice(0, -1)) {
    if (!at[part] || typeof at[part] !== "object" || Array.isArray(at[part])) at[part] = {};
    at = at[part];
  }
  const last = parts[parts.length - 1];
  if ("unset" in spec && same(value, spec.unset)) delete at[last];
  else at[last] = value;
}

export function valueLabel(spec, v) {
  if (v === undefined) return "";
  if (spec.kind === "toggle") return v ? "on" : "off";
  if (spec.label) return spec.label(v) ?? String(v);
  return typeof v === "number" ? String(Math.round(v * 100) / 100) : String(v);
}
