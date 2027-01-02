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
  ["tab.new", {}, "New tab", "tab", [], "terminal, agent, window"],
  ["tab.rename", {}, "Rename tab", "tab", [], "name, window"],
  ["tab.close", {}, "Close tab", "tab", ["close"], ""],
  ["tab.next", {}, "Next tab", "tab", [], ""],
  ["tab.prev", {}, "Previous tab", "tab", [], ""],
  ["tab.move", { by: -1 }, "Move tab left", "tab", [], "reorder"],
  ["tab.move", { by: 1 }, "Move tab right", "tab", [], "reorder"],
  ["tab.settle", {}, "Put tab away", "tab", [], "hide, settle, archive"],
  ["pane.split", { direction: "right" }, "Split pane right", "pane", ["split"], "vertical, vsplit"],
  ["pane.split", { direction: "down" }, "Split pane down", "pane", ["split"], "horizontal, hsplit"],
  ["pane.close", {}, "Close pane", "pane", ["close"], ""],
  ["pane.zoom", {}, "Zoom pane", "pane", [], "maximize, fullscreen, focus mode"],
  ["pane.rename", {}, "Rename pane", "pane", [], "name"],
  ...["left", "right", "up", "down"].map((d) => ["pane.go", { direction: d }, `Focus pane ${d}`, "pane", [], "move, go"]),
  ...["left", "right", "up", "down"].map((d) => ["pane.swap", { direction: d }, `Swap pane ${d}`, "pane", [], "move"]),
  ...["left", "right", "up", "down"].map((d) => ["pane.resize", { direction: d }, `Resize pane ${d}`, "pane", [], "grow, shrink, move border, size"]),
  ["space.new", {}, "New session", "session", ["session"], ""],
  ["space.rename", {}, "Rename session", "session", ["session"], "name"],
  ["space.close", {}, "Close session", "session", ["session", "close"], ""],
  ["space.next", {}, "Next session", "session", ["session"], ""],
  ["space.prev", {}, "Previous session", "session", ["session"], ""],
  ["terminal.open", {}, "New terminal", "terminal", [], "shell"],
  ["terminal.copy", {}, "Copy selection", "terminal", ["clipboard"], ""],
  ["terminal.paste", {}, "Paste", "terminal", ["clipboard"], ""],
  ["terminal.search", {}, "Find in terminal", "terminal", ["scroll"], "search, search terminal"],
  ["terminal.select_all", {}, "Select all", "terminal", [], ""],
  ["terminal.clear_selection", {}, "Clear selection", "terminal", [], ""],
  ["terminal.scroll", { to: "top" }, "Scroll to top", "terminal", ["scroll"], ""],
  ["terminal.scroll", { to: "bottom" }, "Scroll to bottom", "terminal", ["scroll"], ""],
  ["agent.next", {}, "Next agent", "agent", [], ""],
  ["agent.prev", {}, "Previous agent", "agent", [], ""],
  ["layout.reset", {}, "Reset layout", "layout", ["layout"], "default", -30],
  ["layout.clone", {}, "Duplicate layout", "layout", ["layout"], "clone, copy", -30],
  ["window.minimize", {}, "Minimize window", "window", [], ""],
  ["window.maximize", {}, "Maximize window", "window", [], "fullscreen"],
  ["window.close", {}, "Close window", "window", ["quit"], "detach"],
  ["app.zoom_in", {}, "Zoom in", "app", ["size"], ""],
  ["app.zoom_out", {}, "Zoom out", "app", ["size"], ""],
  ["app.zoom_reset", {}, "Reset zoom", "app", ["size"], ""],
  ["app.restart", {}, "Restart Dactyl", "app", ["resume"], "window"],
  ["mod.open", { name: "dactyl-whats-new" }, "What's new", "app", ["update"], "release notes, changes, changelog"],
  ["mod.open", { name: "dactyl-welcome" }, "Welcome", "app", [], "intro, look and layout, onboarding, customize, sidebar, tab bar"],
  ["mod.open", { name: "dactyl-device-switcher" }, "Switch session or machine", "machines", ["machine", "session"], ""],
  ["mod.open", { name: "machine-add" }, "Add a machine", "machines", ["machine"], "add remote host, connect"],
  ["mod.open", { name: "dactyl-pane-menu" }, "Pane menu", "pane", [], ""],
];

// a row that comes first for these words, and for the first three letters of one or more.
// only a title that is exactly what was typed goes before it
export const LEADS = {
  "settings:open": ["settings"],
  "settings:appearance": ["appearance", "theme", "change theme", "color theme"],
  "settings:layout": ["layout"],
  "settings:notifications": ["notifications"],
  "set:appearance": ["dark", "light", "dark mode", "light mode"],
  "set:font": ["font"],
  'cmd:pane.split:{"direction":"right"}': ["split"],
  "cmd:pane.close:{}": ["close", "kill"],
  "cmd:dactyl-topbar.worktrees:{}": ["worktree", "worktrees"],
  "cmd:terminal.open:{}": ["terminal"],
  'cmd:layout.toggle:{"id":"sidebar"}': ["sidebar", "toggle"],
  "cmd:dactyl-topbar.install_update:{}": ["update", "upgrade", "version"],
  "cmd:dactyl-topbar.fullscreen:{}": ["fullscreen"],
  "cmd:dactyl-topbar.undo_close:{}": ["reopen"],
  'cmd:mod.open:{"name":"dactyl-shortcuts"}': ["keys", "help"],
  'cmd:mod.open:{"name":"machine-add"}': ["ssh", "remote", "host"],
  "block:dev.dactyl.browser": ["browser"],
  "layout:back": ["layout", "dactyl"],
};

// an entry, and the command of the top bar that does the same and has the shortcut
export const KEYED = {
  "cmd:space.rename:{}": "dactyl-topbar.rename_session",
  "cmd:window.close:{}": "dactyl-topbar.close_window",
  'cmd:mod.open:{"name":"dactyl-quicklook"}': "dactyl-topbar.quick_look",
  'cmd:mod.open:{"name":"dactyl-leader"}': "dactyl-topbar.leader",
};

// the layouts that come with the window. choosing one leaves Dactyl
export const FOREIGN_LAYOUTS = ["main", "terminals", "win98"];

// what the palette's entry for each section of the settings screen matches, beyond its name
export const SECTION_TOPICS = {
  appearance: ["theme", "font"],
  notifications: ["alerts"],
  keyboard: ["keys"],
  machines: ["machine"],
  about: ["update", "privacy"],
};
export const SECTION_WORDS = { machines: ["phone", "mobile", "rename machine", "remove machine", "update machine"], closing: ["confirm", "ask", "warn"], blocks: ["extension", "addon"] };
export const OPTION_WORDS = { ask_close: ["confirm", "warn"], ask_window: ["confirm", "warn"], sidebar: ["sidebar"], pane_fade: ["dim", "inactive"] };

// commands that need a target, are covered by other entries, do nothing on linux or in Dactyl's window, or leave Dactyl
export const HIDDEN = new Set([
  "space.move", "space.select", "tab.select", "tab.unsettle", "pane.focus", "terminal.keep",
  "terminal.park", "terminal.kill", "terminal.show", "terminal.peek", "terminal.pin", "terminal.select",
  "terminal.adjust_selection", "terminal.send_key", "terminal.right_click", "terminal.paste_image",
  "agent.focus", "agent.select", "layout.set", "layout.toggle", "layout.show", "layout.hide", "layout.resize",
  "layout.select", "mod.open", "mod.clone", "overlay.close", "app.palette", "app.theme",
  "app.welcome", "app.whats_new", "app.quit", "app.hide", "app.hide_others", "app.show_all", "app.settings",
  "app.help", "app.feedback", "app.check_updates", "app.download_update", "app.update", "app.update_core", "app.reset", "layout.switch",
]);

const steps = (from, to, by) => {
  const out = [];
  for (let v = from; v <= to + 1e-9; v += by) out.push(Math.round(v * 100) / 100);
  return out;
};
const percent = (v) => `${Math.round(v * 100)}%`;

// settings.json keys, limits and defaults as the app's own settings screen and AGENTS.md give them
// kind toggle: off is the value written for "off", and on removes the key; unset: remove the key instead of writing that value
export const SETTINGS = [
  { key: "zoom", title: "Zoom", where: "look", kind: "choice", def: 1, values: steps(0.5, 3, 0.1), label: percent, topics: ["size"] },
  { key: "font_size", title: "Terminal font size", where: "look", kind: "choice", values: steps(8, 32, 1), topics: ["size", "font"] },
  { key: "font", title: "Terminal font", where: "look", kind: "font", def: "JetBrains Mono", topics: ["font"], words: "family, monospace" },
  { key: "ui_font", title: "Interface font", where: "look", kind: "font", def: "Geist", topics: ["font"], words: "family, ui" },
  { key: "font_weight", title: "Font weight", where: "terminal", kind: "choice", def: 500, values: steps(100, 900, 100), topics: ["font"], words: "bold, thin, terminal font weight" },
  { key: "font_ligatures", title: "Font ligatures", where: "look", kind: "toggle", def: false, topics: ["font"], words: "" },
  { key: "appearance", title: "Light or dark", where: "look", kind: "choice", def: null, values: [null, "light", "dark"], label: (v) => (v === null ? "Match system" : v === "light" ? "Light" : "Dark"), unset: null, topics: ["appearance", "theme"], words: "ui theme" },
  { key: "terminal_line_height", title: "Line height", where: "terminal", kind: "choice", def: 1, values: steps(0.8, 2, 0.1), label: percent, topics: [], words: "spacing, row height, terminal line height" },
  { key: "terminal_cell_width", title: "Letter spacing", where: "terminal", kind: "choice", def: 1, values: steps(0.8, 2, 0.05), label: percent, topics: [], words: "terminal cell width, column width" },
  { key: "terminal_scroll_speed", title: "Scroll speed", where: "terminal", kind: "choice", def: 1, values: [0.1, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 5], label: percent, topics: ["scroll"], words: "wheel, trackpad, terminal scroll speed" },
  { key: "terminal_rtl", title: "Right-to-left text", where: "terminal", kind: "toggle", def: false, topics: [], words: "rtl, arabic, hebrew, bidi" },
  { key: "pane_scrollbars", title: "Scrollbar", where: "terminal", kind: "toggle", def: true, topics: ["scroll"], words: "pane scrollbars" },
  { key: "minimum_contrast", title: "Minimum text contrast", where: "terminal", kind: "choice", def: 1, values: [1, 1.6, 3, 4.5, 7], topics: [], words: "readability, accessibility" },
  { key: "sounds.enabled", title: "Sounds", where: "alerts", kind: "toggle", def: true, topics: ["alerts"], words: "mute, audio, alert sounds" },
  { key: "updates", title: "Check for updates daily", where: "updates", kind: "toggle", def: true, off: "off", topics: ["update"], words: "automatic, app updates" },
  { key: "telemetry", title: "Share usage data with the window's maker", where: "privacy", kind: "toggle", def: true, unset: true, topics: ["privacy"], words: "usage data for the window's maker", boost: -10 },
];

// rows of the settings screen that the palette opens there: section, row, title, words
export const SETTING_ROWS = [
  ["keyboard", "preset", "Key preset", "tmux, herdr, rex, prefix, ctrl-b, keybindings"],
  ["appearance", "terminal_colors", "Terminals use the theme's colors", "pywal, palette, ansi, background"],
  ["terminal", "copy_on_select", "Copy when you select", "clipboard, mouse, copy on select"],
  ["terminal", "copied", "Show when something is copied", "clipboard, toast, notice, copy"],
  ["terminal", "clipboard_write", "Programs can set the clipboard", "osc 52, permission"],
  ["terminal", "history", "History kept per terminal", "scrollback, lines, buffer, memory"],
  ["terminal", "restore_screen", "Show the old screen after a restart", "restore, resume, scrollback"],
  ["terminal", "relaunch", "Start programs again after a restart", "restore, resume, relaunch"],
  ["terminal", "shell", "Default shell", "bash, zsh, fish"],
  ["terminal", "worktrees", "Folder for new worktrees", "directory, path, git"],
  ["terminal", "tab_names", "Tab names", "worktree, git branch, folder, title, rename"],
  ["terminal", "task_titles", "Name agent tabs after their task", "tab title, rename"],
  ["terminal", "links_open", "Links that open in a browser pane", "web, url, click, localhost"],
  ["terminal", "links_new", "Open a new pane when the tab has none", "web links, browser"],
  ["terminal", "links_program", "Open browser panes with", "web links, program, chrome"],
  ["notifications", "sound_blocked", "Sound when an agent needs you", "alert, mp3, blocked"],
  ["notifications", "sound_done", "Sound when an agent finishes", "alert, mp3, finished"],
  ["notifications", "test_sound", "Test the sound", "alert, audio"],
  ["notifications", "notify_needs", "Notify when an agent needs you", "notifications, alert, blocked, permission"],
  ["notifications", "notify_done", "Notify when an agent finishes", "notifications, alert, done"],
  ["notifications", "notify_desktop", "Desktop notifications", "system, alert, popup"],
  ["notifications", "notify_window", "Notifications in the window", "toast, popup"],
  ["notifications", "notify_test", "Test a desktop notification", "alert, system"],
  ["machines", "rex_apps", "Let Rex's apps connect", "phone, mobile, iphone"],
  ["agents", "reporter", "Reopen other agents after a restart", "resume, codex, opencode, gemini"],
  ["about", "whats_new_offer", "Offer what's new after an update", "release notes, changelog, popup"],
  ["about", "shared_what", "What is shared", "telemetry, privacy"],
  ["about", "copy_version", "Version details", "copy, bug report, support"],
  ["about", "copy_debug", "Debug details", "copy, bug report, support"],
  ["about", "source", "Source code", "github, repository"],
  ["about", "problem", "Report a problem", "bug, issue, feedback, github"],
  ["about", "star", "Star Dactyl on GitHub", "support, repository"],
  ["about", "license", "License", "mit, legal"],
  ["about", "reset", "Reset settings", "default, restore, factory"],
  ["about", "herdr", "More settings", "advanced, other layouts"],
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
  if ("off" in spec) value ? delete at[last] : (at[last] = spec.off);
  else if ("unset" in spec && same(value, spec.unset)) delete at[last];
  else at[last] = value;
}

export function valueLabel(spec, v) {
  if (v === undefined) return "";
  if (spec.kind === "toggle") return v ? "on" : "off";
  if (spec.label) return spec.label(v) ?? String(v);
  return typeof v === "number" ? String(Math.round(v * 100) / 100) : String(v);
}
