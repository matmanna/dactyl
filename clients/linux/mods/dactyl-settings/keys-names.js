// readable names for whatever keys.json can bind

export const GROUPS = ["Sessions", "Tabs", "Panes", "Agents", "Terminal", "Window", "Dactyl", "Plugins", "Other"];

const DIRS = ["left", "right", "up", "down"];
const each = (command, title) => Object.fromEntries(DIRS.map((d) => [`${command}:${d}`, title(d)]));

const NAMES = {
  Sessions: {
    "space.new": "New session", "space.close": "Close session", "space.rename": "Rename session", "dactyl-topbar.rename_session": "Rename session",
    "space.next": "Next session", "space.prev": "Previous session", "space.select": "Go to session",
    "space.move": "Move session", "dactyl-topbar.host": "New session on a machine",
    "dactyl-topbar.session_menu": "Session menu", "dactyl-topbar.group_menu": "Group menu",
    "dactyl-topbar.worktrees": "Open worktree", "mod.open:dactyl-worktrees": "Open worktree", "dactyl-topbar.go": "Go to anything",
    "dactyl-topbar.worktree_new": "New worktree", "dactyl-topbar.worktree_rename": "Rename worktree", "dactyl-topbar.worktree_delete": "Delete worktree",
    "dactyl-topbar.filter": "Filter the session list", "dactyl-topbar.refresh": "Refresh sessions",
  },
  Tabs: {
    "tab.new": "New tab", "tab.close": "Close tab", "tab.rename": "Rename tab", "tab.next": "Next tab",
    "tab.prev": "Previous tab", "tab.select": "Go to tab", "tab.move": "Move tab",
    "tab.move:-1": "Move tab left", "tab.move:1": "Move tab right", "tab.settle": "Put tab away",
    "tab.unsettle": "Bring tab back", "dactyl-topbar.close_tab": "Close tab",
    "dactyl-topbar.tab_menu": "Tab menu", "dactyl-topbar.unread": "Mark tab unread or read",
  },
  Panes: {
    "pane.split": "Split pane", ...each("pane.split", (d) => `Split pane ${d}`),
    "pane.go": "Focus another pane", ...each("pane.go", (d) => `Focus pane ${d}`),
    "pane.swap": "Swap panes", ...each("pane.swap", (d) => `Swap pane ${d}`),
    ...each("pane.resize", (d) => `Resize pane ${d}`),
    "pane.resize": "Resize pane", "pane.close": "Close pane", "pane.zoom": "Zoom pane", "pane.rename": "Rename pane", "pane.focus": "Focus pane",
    "dactyl-topbar.close": "Close pane, tab or window", "dactyl-topbar.close_pane": "Close pane",
    "dactyl-topbar.split_left": "Split pane left", "dactyl-topbar.split_up": "Split pane up",
    "dactyl-topbar.split_auto": "Split pane best fit",
    "dactyl-topbar.tab_split_left": "Move tab into split on the left", "dactyl-topbar.tab_split_right": "Move tab into split on the right",
    "dactyl-topbar.tab_split_up": "Move tab into split above", "dactyl-topbar.tab_split_down": "Move tab into split below",
    "dactyl-topbar.pane_to_tab": "Move pane to new tab",
    "dactyl-topbar.tab_to_session": "Move tab to session", "dactyl-topbar.pane_to_session": "Move pane to session",
    "dactyl-topbar.pane_next": "Focus next pane", "dactyl-topbar.pane_prev": "Focus previous pane",
    "dactyl-topbar.back": "Go back", "dactyl-topbar.forward": "Go forward",
    "dactyl-topbar.go_dir": "Go to directory", "dactyl-topbar.insert_path": "Insert file path",
    "dactyl-topbar.page_reload": "Reload page", "dactyl-topbar.page_address": "Copy page address", "dactyl-topbar.page_outside": "Open page in my own browser",
    "dactyl-topbar.page_pick": "Pick element", "dactyl-topbar.page_screenshot": "Screenshot page", "dactyl-topbar.page_screenshot_full": "Screenshot full page",
    "dactyl-topbar.page_devtools": "Toggle devtools",
    "dactyl-topbar.quick_look": "Quick look", "mod.open:dactyl-quicklook": "Quick look",
    "mod.open:dactyl-go": "Go to directory", "dactyl-topbar.float": "Float pane or dock it back",
    "dactyl-topbar.float_min": "Minimize floating pane",
    "dactyl-topbar.float_min_all": "Minimize all floating panes",
    "dactyl-topbar.undo_close": "Undo close",
    "mod.open:dactyl-pane-menu": "Pane menu", "dactyl-topbar.reveal_headers": "Reveal pane headers",
  },
  Agents: {
    "agent.next": "Next agent", "agent.prev": "Previous agent", "agent.select": "Go to agent",
    "agent.focus": "Focus agent", "dactyl-topbar.activity": "Agent activity",
    "mod.open:dactyl-activity": "Agent activity",
  },
  Terminal: {
    "terminal.copy": "Copy selection", "terminal.paste": "Paste", "terminal.paste_image": "Paste image",
    "terminal.search": "Find in terminal", "terminal.open": "New terminal", "terminal.select_all": "Select all",
    "terminal.clear_selection": "Clear selection", "terminal.pin": "Pin terminal", "terminal.kill": "End terminal",
    "terminal.park": "Hide terminal and keep it running", "terminal.keep": "Bring a hidden terminal back",
    "terminal.peek": "Peek at terminal", "terminal.show": "Show terminal", "terminal.right_click": "Right-click menu",
    "terminal.select": "Select text", "terminal.adjust_selection": "Extend selection", "terminal.send_key": "Send a key",
    "terminal.scroll": "Scroll", "terminal.scroll:-1": "Scroll up a page", "terminal.scroll:1": "Scroll down a page",
    "terminal.scroll:top": "Scroll to top", "terminal.scroll:bottom": "Scroll to bottom",
    "send:\u0017": "Delete the word before the cursor", "send:\u001bb": "Move back one word",
    "send:\u001bf": "Move forward one word", "terminal.send_key:ctrl-u": "Delete to the start of the line",
    "send:\u0002": "Send Ctrl+B to the terminal", "terminal.send_key:ctrl-a": "Go to the start of the line", "terminal.send_key:ctrl-e": "Go to the end of the line", "mod.open:dactyl-copy-mode": "Enter copy mode",
  },
  Window: {
    "app.zoom_in": "Zoom in", "app.zoom_out": "Zoom out", "app.zoom_reset": "Reset zoom",
    "window.close": "Close window", "window.minimize": "Minimize window", "window.maximize": "Maximize window",
    "app.hide": "Hide app", "app.hide_others": "Hide other apps", "app.show_all": "Show all apps",
    "app.restart": "Restart Dactyl", "app.quit": "Quit",
    "dactyl-topbar.fullscreen": "Toggle full screen", "dactyl-topbar.close_window": "Close window",
    "dactyl-topbar.reveal_bar": "Reveal the tab bar", "dactyl-topbar.layout": "Toggle sidebar", "layout.toggle:sidebar": "Toggle sidebar",
    "layout.toggle": "Show or hide part of the window", "layout.show": "Show part of the window",
    "layout.hide": "Hide part of the window", "layout.resize": "Resize part of the window",
    "layout.select": "Switch panel", "layout.switch": "Next layout", "layout.set": "Set layout",
    "layout.reset": "Reset layout", "layout.clone": "Duplicate layout",
  },
  Dactyl: {
    "mod.open:dactyl-palette": "Command palette", "app.palette": "Command palette",
    "mod.open:dactyl-settings": "Open settings", "app.settings": "Open settings",
    "mod.open:dactyl-shortcuts": "Keyboard shortcuts", "app.help": "Keyboard shortcuts",
    "mod.open:dactyl-device-switcher": "Switch session or machine", "mod.open:picker": "Switch session or machine",
    "mod.open:dactyl-ports": "Ports", "mod.open:dactyl-own-theme": "Add a theme", "mod.open:dactyl-files": "Send or download files",
    "mod.open:dactyl-rex": "Connect to a Rex server",
    "mod.open:dactyl-scripts": "Run script action", "mod.open:dactyl-leader": "Key sequences",
    "mod.open:dactyl-diagnostics": "Diagnostics",
    "mod.open:dactyl-welcome": "Welcome", "mod.open:dactyl-whats-new": "What's new", "mod.open:dactyl-core-switch": "Switch core",
    "mod.open:dactyl-telemetry": "Share anonymous usage data", "mod.open:machine-add": "Add a machine", "mod.open": "Open a panel",
    "dactyl-topbar.leader": "Key sequences", "dactyl-topbar.diagnostics": "Diagnostics",
    "dactyl-topbar.install_update": "Check for updates", "dactyl-topbar.relaunch_idle": "Relaunch when idle",
    "dactyl-toast.dismiss": "Dismiss notifications", "mod.clone": "Duplicate a mod", "overlay.close": "Close dialog",
    "app.welcome": "Welcome", "app.whats_new": "What's new", "app.feedback": "Send feedback",
    "app.check_updates": "Check for window app updates", "app.download_update": "Download window app update", "app.update": "Install window app update",
    "app.update_core": "Update core", "app.reset": "Reset to the default screen", "app.theme": "Change theme",
  },
};

const KNOWN = new Map();
for (const [group, list] of Object.entries(NAMES)) for (const [id, title] of Object.entries(list)) KNOWN.set(id, { group, title });
const ORDER = new Map([...KNOWN.keys()].map((id, i) => [id, i]));

const sentence = (s) => {
  const words = String(s).replace(/[-_.]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

// an action as keys() gives it: "pane.go:left", "send:..." or a command with args as JSON
export function parts(action) {
  if (action.startsWith("{")) {
    try {
      const { command, args = {} } = JSON.parse(action);
      return { command, arg: args.name ?? args.direction ?? args.by ?? args.pages ?? args.to ?? args.index ?? args.id ?? null };
    } catch {
      return { command: action, arg: null };
    }
  }
  const at = action.indexOf(":");
  return at < 0 ? { command: action, arg: null } : { command: action.slice(0, at), arg: action.slice(at + 1) };
}

// what init.lua and its plugins bind, by command: { title, order }
let plugins = new Map();
export function setPlugins(bindings) {
  plugins = new Map(bindings.filter((b) => !b.mode).map((b, i) => [b.command, { title: b.run ? nameFor(b.run[1]?.direction ? `${b.run[0]}:${b.run[1].direction}` : b.run[0]).title : b.title, order: 800 + i / 1000 }]));
}

export function nameFor(action) {
  const plugin = plugins.get(action);
  if (plugin) return { group: "Plugins", ...plugin };
  const { command, arg } = parts(action);
  const id = arg === null ? command : `${command}:${arg}`;
  const exact = KNOWN.get(id);
  if (exact) return { ...exact, order: ORDER.get(id) };
  if (command === "send") return { group: "Terminal", title: `Type ${JSON.stringify(String(arg))}`, order: 900 };
  if (command.startsWith("dactyl-topbar.leader_")) return { group: "Dactyl", title: `Key sequence ${command.slice(21)}`, order: 901 };
  if (command === "mod.open") return { group: "Other", title: `Open ${sentence(arg).toLowerCase()}`, order: 902 };
  const known = KNOWN.get(command);
  if (known) return { group: known.group, title: `${known.title} ${arg}`, order: ORDER.get(command) + Number(arg) / 1000 || ORDER.get(command) };
  // someone's own mod: its command read as words
  const [mod, verb] = command.split(".");
  return { group: "Other", title: verb ? `${sentence(verb)} (${sentence(mod).toLowerCase()})` : sentence(command), order: 903 };
}

// commands that need something pointed at, or only mean something from a script
const UNLISTED = new Set([
  "space.select", "space.move", "tab.select", "tab.move", "pane.split", "pane.go", "pane.swap", "pane.focus", "agent.select",
  "agent.focus", "layout.toggle", "layout.show", "layout.hide", "layout.resize", "layout.select", "layout.set", "mod.open",
  "mod.clone", "overlay.close", "app.theme", "app.hide", "app.hide_others", "app.show_all", "terminal.keep", "terminal.park",
  "terminal.kill", "terminal.show", "terminal.peek", "terminal.right_click", "terminal.select", "terminal.adjust_selection",
  "terminal.send_key", "terminal.scroll", "send:\u0002", "mod.open:dactyl-go", "mod.open:picker",
  "mod.open:dactyl-pane-menu",
]);

// every action that can be given a key even while it has none
export const LISTED = [...KNOWN.keys()].filter((id) => !UNLISTED.has(id));
