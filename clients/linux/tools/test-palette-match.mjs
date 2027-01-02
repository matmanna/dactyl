// run: node clients/linux/tools/test-palette-match.mjs
// what the palette lists and in which order, from its own code with stand-ins for herdr-app
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { rank, scoreText } from "../shared/dactyl-match.js";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const text = (path) => readFileSync(here + path, "utf8");
const json = (path) => JSON.parse(text(path));
const mods = readdirSync(`${here}mods`).filter((m) => existsSync(`${here}mods/${m}/mod.json`));
const layoutFile = json("layout/dactyl.json");
const choices = Object.fromEntries(Object.entries(layoutFile.options).map(([k, o]) => [k, o.default]));
const bindings = {};
for (const file of ["setup/herdr-keys.json", "keys.json"]) for (const [section, list] of Object.entries(json(file))) bindings[section] = { ...bindings[section], ...list };
const tab = (id, name, active = false) => ({ id, name, active });
const pane = (id, tabId, program, cwd, focused = false) => ({ pane: id, tab: tabId, terminal: `t-${id}`, name: "", title: "", cwd, focused, program: { key: program, name: program } });

const world = {
  shared: {
    layout: "dactyl",
    "dactyl.blocks": [{ flavor: "dev.dactyl.browser", title: "Browser", about: "Web pages in a pane", plugin: "", settings: [{ label: "Logins" }] }],
    "dactyl.plugins": { plugins: [] },
    "dactyl.undo": [{}], "dactyl.floats": [{ terminal: "t-p9" }], "dactyl.rex.actions": null,
  },
  terminals: [{ address: "t-p1", foreground: { name: "dactyl-browser" } }], agents: [{ terminal: "t-p2" }],
  updates: { app: { ready: "2.0" } }, options: { bar_hidden: true, pane_headers: "hidden" }, groups: '{"of":{"s1":"work"}}',
  names: [], layout: layoutFile, extra: { "machine-add": "{}" },
};
const colors = { background: "#111111", chrome: "#111111", foreground: "#eeeeee", accent: "#3355ff" };
const themeNames = readdirSync(`${here}theme`).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5));
const host = {
  exec: async (command, args) => ({ code: 0, stdout: command === "ls" ? [...mods, ...Object.keys(world.extra)].join("\n") : "", stderr: "" }),
  readTextFile: async (path) => {
    const mod = path.match(/^\/a\/mods\/([^/]+)\/mod\.json$/)?.[1];
    if (mod) return world.extra[mod] ?? (mods.includes(mod) ? text(`mods/${mod}/mod.json`) : null);
    if (path.endsWith("/groups.json")) return world.groups;
    return path.endsWith("/config.toml") ? "" : null;
  },
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; },
  spaces: () => [
    { id: "s1", name: "api", folder: "/h/code/api", active: true, tabs: [tab("1", "server", true), tab("2", "claude")] },
    { id: "s2", name: "website", folder: "/h/code/website", branch: "redesign", tabs: [tab("3", "1", true)] },
    { id: "s3", name: "notes", folder: "/h/notes", tabs: [tab("4", "1", true)] },
  ],
  panes: () => [pane("p1", "1", "node", "/h/code/api", true), pane("p2", "2", "claude", "/h/code/api"), pane("p3", "3", "bash", "/h/code/website"), pane("p4", "4", "bash", "/h/notes")],
  terminals: () => world.terminals, machines: () => [{ name: "" }, { name: "buildbox", layout: "ready" }],
  commands: () => world.names.map((name) => ({ name, about: "", args: [] })),
  keys: () => Object.entries(bindings).flatMap(([section, list]) => Object.entries(list).map(([keys, a]) => ({ section, keys, action: typeof a === "string" ? a : JSON.stringify(a) }))),
  layout: () => world.layout, layoutOptions: () => ({ ...choices, ...world.options }), layouts: () => ["dactyl", "dactyl-glass", "dactyl-frost", "main", "terminals", "win98"],
  theme: () => colors, themes: () => themeNames.map((name) => ({ name, light: /light|milk|mint|fog|dawn/.test(name), colors: name === "dactyl" ? colors : {} })),
  settings: () => ({ zoom: 1 }), fonts: () => [], telemetry: () => ({ setting: false }), updates: () => world.updates, window: () => ({ platform: "linux" }),
  checking: () => false, appHome: () => "/a", home: () => "/h", props: () => ({}), focused: () => null, agents: () => world.agents,
};
globalThis.H = new Proxy(host, { get: (t, k) => t[k] ?? (() => undefined) });

const load = fakeHost({ "main.js": "mods/dactyl-palette/main.js", "catalog.js": "mods/dactyl-palette/catalog.js" });
const { COMMANDS, HIDDEN, LEADS, KEYED, SETTINGS, readSetting, writeSetting } = await load("catalog.js");
const { default: Palette } = await load("main.js");
world.names = [...new Set([...COMMANDS.map((c) => c[0]), ...HIDDEN, "layout.toggle"])];

async function open() {
  const jobs = [];
  const cx = { notify() {}, bind_keys() {}, focus_handle: () => ({ focus() {} }), timer: { after() {}, every() {} }, sleep: () => new Promise(() => {}), spawn: (fn) => { jobs.push(fn(cx)); } };
  const view = new Palette();
  view.init({}, cx);
  await Promise.race([Promise.all(jobs), new Promise((done) => setTimeout(done, 300))]);
  return view.index;
}
const entries = await open();
const titles = (query, list = entries) => rank(query, list).map((r) => r.e.title);

// [what is typed, the title expected first or a list where any may be, titles that must be in the first six]
const cases = [
  // look
  ["appear", "Settings: Appearance", ["Light or dark"]],
  ["appearance", "Settings: Appearance", ["Light or dark"]],
  ["dark", "Light or dark", ["Theme: Merino Dark"]],
  ["dark mode", "Light or dark"],
  ["light", "Light or dark", ["Theme: Dactyl Light"]],
  ["theme", "Settings: Appearance", ["Theme: Dactyl"]],
  ["change theme", "Settings: Appearance"],
  ["color theme", "Settings: Appearance"],
  ["colour", ["Add a theme", "Light or dark", "Theme: Dactyl"]],
  [":night", "Theme: Dactyl Night"],
  [":glass", "Glass window"],
  ["glass", "Glass window"],
  ["transparent", "Glass window"],
  ["opacity", "Glass window"],
  ["blur", "Glass window"],
  ["font", "Terminal font", ["Terminal font size", "Interface font", "Font ligatures"]],
  ["#font", "Terminal font", ["Font ligatures", "Interface font", "Terminal font size"]],
  ["font size", "Terminal font size", ["Zoom", "Zoom in", "Zoom out"]],
  ["text size", ["Zoom", "Zoom in", "Terminal font size"], ["Zoom", "Zoom in", "Zoom out", "Terminal font size"]],
  ["bigger", ["Zoom in", "Zoom", "Terminal font size"]],
  ["zoom", "Zoom", ["Zoom in", "Zoom out", "Zoom pane"]],
  ["ligatures", "Font ligatures"],
  ["letter spacing", "Letter spacing"],
  ["animation", "Reduce motion"],
  ["gaps", "Pane gaps"],
  // tabs, panes and sessions
  ["new", "New tab", ["New session"]],
  ["new tab", "New tab"],
  ["nt", "New tab"],
  ["ns", "New session"],
  ["new window", "New tab"],
  ["new workspace", "New session"],
  ["workspace", "New session"],
  ["split", "Split pane right", ["Split pane down"]],
  ["split right", "Split pane right"],
  ["vsplit", "Split pane right"],
  ["spr", "Split pane right"],
  ["close", "Close pane", ["Close tab", "Close session", "Close window"]],
  [">close", "Close pane", ["Close tab", "Close session", "Close window"]],
  ["kill", "Close pane"],
  ["kill session", "Close session"],
  ["undo", "Undo close"],
  ["reopen", "Undo close"],
  ["rename", "Rename tab", ["Rename pane", "Rename session"]],
  ["rename window", "Rename tab"],
  ["go back", "Go back"],
  ["previous pane", ["Focus previous pane", "Go back"]],
  ["float", "Float pane or dock it back"],
  ["maximize", ["Maximize window", "Zoom pane"]],
  ["fullscreen", "Toggle full screen"],
  ["quit", "Close window"],
  ["detach", ["Close window", "Float pane or dock it back"]],
  ["website", "website"],
  ["@api", "api", ["api / server", "api / claude"]],
  ["claude", "api / claude"],
  ["worktree", "Open worktree"],
  ["wor", "Open worktree"],
  ["branch", "Open worktree"],
  ["unread", "Mark tab unread or read"],
  // terminal
  ["terminal", "New terminal", ["Terminal font"]],
  ["copy", "Copy selection"],
  ["paste", "Paste"],
  ["find", "Find in terminal"],
  ["search", "Find in terminal"],
  ["scroll speed", "Scroll speed"],
  ["scrollback", "Scrollback and restore file"],
  ["clear", "Clear selection"],
  // machines
  ["ssh", "Add a machine", ["Switch session or machine", "New session on a machine"]],
  ["remote", "Add a machine"],
  ["add remote host", "Add a machine"],
  ["machine", ["Switch session or machine", "Add a machine"]],
  ["buildbox", "New session on buildbox"],
  ["phone", "Let Rex's apps connect", ["Settings: Machines"]],
  // the window
  ["settings", "Open settings"],
  ["set", "Open settings"],
  ["preferences", "Open settings"],
  ["config", "Open settings"],
  ["setings", "Open settings"],
  ["layout", "Settings: Layout"],
  ["lay", "Settings: Layout"],
  ["sidebar", "Toggle sidebar", ["Sidebar position"]],
  ["side", "Toggle sidebar"],
  ["sidbar", ["Toggle sidebar", "Sidebar position"]],
  ["toggle", "Toggle sidebar"],
  ["update", "Check for updates", ["Check for updates daily"]],
  ["upgrade", "Check for updates"],
  ["install update", "Check for updates"],
  ["restart", "Restart Dactyl"],
  ["relaunch", ["Restart Dactyl", "Relaunch when idle"]],
  ["keys", "Keyboard shortcuts", ["Settings: Keyboard"]],
  ["key", "Keyboard shortcuts"],
  ["shortcut", "Keyboard shortcuts"],
  ["help", "Keyboard shortcuts"],
  ["prefix", "Key sequences"],
  ["notif", "Settings: Notifications", ["Notify when an agent needs you"]],
  ["sound", "Sounds"],
  ["mute", "Sounds"],
  ["confirm", ["Settings: Closing", "Ask before closing a pane, tab or session"]],
  ["activity", "Agent activity"],
  ["telemetry", "Share anonymous usage data", ["Share usage data with the window's maker", "Settings: About"]],
  ["telemtry", "Share anonymous usage data"],
  ["privacy", "Share anonymous usage data"],
  ["bug", "Diagnostics"],
  ["port", "Ports"],
  ["tunnel", "Ports"],
  // blocks
  ["browser", "Open Browser", ["Settings: Browser"]],
  ["brow", "Open Browser"],
  ["plugin", "Add plugin"],
  ["extension", ["Add plugin", "Settings: Blocks"]],
  ["screenshot", "Screenshot page"],
  ["devtools", "Toggle devtools"],
  ["resize", ["Resize pane left", "Resize pane right", "Resize pane up", "Resize pane down"]],
  ["copy on select", "Copy when you select"],
  ["default shell", "Default shell"],
  ["remove machine", "Settings: Machines"],
  ["worktree folder", "Folder for new worktrees"],
  ["desktop notif", "Desktop notifications"],
  ["reset settings", "Reset settings"],
  ["source code", "Source code"],
  ["more settings", "More settings"],
  ["qqqq", null],
];

const pad = (s, n) => String(s).padEnd(n);
for (const [query, first, also = []] of cases) {
  const got = titles(query);
  const firstOk = first === null ? got.length === 0 : [first].flat().includes(got[0]);
  check(`${pad(query, 16)} ${got[0] ?? "(nothing)"}`, firstOk && also.every((t) => got.slice(0, 6).includes(t)), { want: first, got: got.slice(0, 6) });
}

// people who learned a name still find the row by it
const renamed = {
  "Toggle glass": "Glass window", "Terminal line height": "Line height", "Terminal cell width": "Letter spacing", "Terminal font weight": "Font weight",
  "Terminal scroll speed": "Scroll speed", "Pane scrollbars": "Scrollbar", "Alert sounds": "Sounds", "App updates": "Check for updates daily",
  "Telemetry: turn on or off": "Share anonymous usage data", "Resume rules: open config file": "Scrollback and restore file", "Sidebar activity view": "Agent activity",
  "Install update": "Check for updates", "Add remote host": "Add a machine", "New session on host": "New session on a machine", "Search terminal": "Find in terminal",
  "Navigate back": "Go back", "Navigate forward": "Go forward", "Insert path": "Insert file path", "Focus tab filter": "Filter the session list",
  "Toggle unread on tab": "Mark tab unread or read", "Minimize floating window": "Minimize floating pane", "Minimize all floating windows": "Minimize all floating panes",
  "Key sequence leader": "Key sequences", "Browser settings": "Settings: Browser", "Usage data for the window's maker": "Share usage data with the window's maker",
};
for (const [old, now] of Object.entries(renamed)) eq(`${old} finds ${now}`, titles(old)[0], now);

const all = entries.map((e) => e.title);
const commandsOnly = entries.filter((e) => e.scope !== "place").map((e) => e.title);
eq("no two rows have one title", commandsOnly.filter((t, i) => commandsOnly.indexOf(t) !== i), []);
eq("every leading row exists", Object.keys(LEADS).filter((id) => id !== "layout:back" && !entries.some((e) => e.id === id)), []);
eq("titles start with a capital", commandsOnly.filter((t) => t[0] !== t[0].toUpperCase()), []);
eq("the right column has names, not ids", [...new Set(entries.map((e) => e.where))].filter((w) => !/^[A-Z][a-z]+$/.test(w)), []);
eq("a command shows the shortcut of its twin", Object.keys(KEYED).filter((id) => !entries.find((e) => e.id === id)?.key), []);

// one action has one name in the palette and in the keyboard settings
const { nameFor } = await fakeHost({ "keys-names.js": "mods/dactyl-settings/keys-names.js" })("keys-names.js");
const spelled = (id) => { const [, name, args] = id.match(/^cmd:([^:]+):(.*)$/); return args === "{}" ? name : JSON.stringify({ command: name, args: JSON.parse(args) }); };
const other = ["Toggle files and changes panel"];
eq("and the keyboard settings use the same names", entries.filter((e) => e.id.startsWith("cmd:") && !other.includes(e.title))
  .map((e) => [e.title, nameFor(spelled(e.id)).title]).filter(([a, b]) => a !== b), []);

// rows of the settings screen
const { SETTING_ROWS } = await load("catalog.js");
const settingsCode = readdirSync(`${here}mods/dactyl-settings`).filter((f) => f.endsWith(".js")).map((f) => text(`mods/dactyl-settings/${f}`)).join("\n");
eq("settings rows are in the settings screen by that title", SETTING_ROWS.filter(([, , title]) => !settingsCode.includes(`"${title}"`)).map((r) => r[2]), []);
eq("and by that id", SETTING_ROWS.map((r) => r[1]).filter((id) => !new RegExp(`"${id}"|\\bid: "${id}"`).test(settingsCode) && !/^(sound_|links_)/.test(id)), []);
eq("copy and paste show their shortcuts", ["Copy selection", "Paste"].filter((t) => !entries.find((e) => e.title === t)?.key), []);

// commands with nothing to act on
const busy = { shared: { ...world.shared }, terminals: world.terminals, agents: world.agents, updates: world.updates, options: world.options, groups: world.groups };
Object.assign(world, { terminals: [], agents: [], updates: null, options: {}, groups: null, shared: { ...world.shared, "dactyl.undo": [], "dactyl.floats": [] } });
const quiet = (await open()).map((e) => e.title);
eq("commands with nothing to act on are left out", all.filter((t) => !quiet.includes(t)).sort(), [
  "Copy page address", "Group menu", "Minimize all floating panes", "Minimize floating pane", "Next agent", "Open page in my own browser", "Pick element", "Previous agent",
  "Relaunch when idle", "Reload page", "Reveal pane headers", "Reveal the tab bar", "Screenshot full page", "Screenshot page", "Toggle devtools", "Undo close",
]);
Object.assign(world, busy);

// the welcome page beside a terminal
{
  const { spaces, panes } = globalThis.H;
  const tab = (id, active) => ({ id, index: Number(id), name: id, active });
  Object.assign(globalThis.H, {
    spaces: () => [{ id: "s", index: 1, name: "website", tabs: [tab("1", false), tab("2", true)] }, { id: "w", index: 2, name: "Welcome", tabs: [tab("3", true)] }],
    panes: () => [{ pane: "p1", tab: "1", program: { key: "shell", name: "bash" } }, { pane: "p2", tab: "2", mod: "dactyl-welcome" }, { pane: "p3", tab: "3", mod: "dactyl-welcome" }],
  });
  const places = (await open()).filter((e) => e.scope === "place" && e.group === "Sessions").map((e) => e.id);
  eq("the welcome page is no session, and the terminal beside it is in reach", places, ["space:s", "tab:1"]);
  Object.assign(globalThis.H, { spaces, panes });
}

// leaving Dactyl by accident
eq("the window's own layouts are not listed", all.filter((t) => /^Layout: (Main|Terminals|Win98)|Next layout|default screen|Back to/.test(t)), []);
world.shared.layout = "main";
world.layout = { root: { children: [{ id: "sidebar", mod: "spaces" }] } };
const away = await open();
eq("from another layout, layout goes back", titles("layout", away)[0], "Back to Dactyl's layout");
eq("so does dactyl", titles("dactyl", away)[0], "Back to Dactyl's layout");
eq("with Dactyl's layout", away.find((e) => e.id === "layout:back").steps, [["layout.switch", { name: "dactyl" }]]);
world.shared.layout = "dactyl";
world.layout = layoutFile;

world.extra["my-notes"] = JSON.stringify({ title: "Notes", palette: [{ title: "find my note", command: "mod.open", args: { name: "my-notes" }, group: "Writing" }] });
const mine = (await open()).find((e) => e.title === "find my note");
eq("another mod's command keeps its title and group", [mine?.group, mine?.where], ["Mods", "Writing"]);

const daily = SETTINGS.find((s) => s.key === "updates");
const saved = {};
writeSetting(saved, daily, false);
eq("daily checks off is written", readSetting(saved, "updates"), "off");
writeSetting(saved, daily, true);
eq("and on takes it out", saved, {});

check("prefix beats word start", scoreText("tab", "Tab one").score > scoreText("tab", "New tab").score);
check("word start beats acronym", scoreText("n", "New tab").score > scoreText("nt", "New tab").score);
check("acronym beats subsequence", scoreText("nt", "New tab").score > scoreText("nb", "New tab").score);
eq("highlight marks matched letters", scoreText("nt", "New tab").hits, [0, 4]);
eq("scattered letters do not match", scoreText("xyz", "New tab"), null);
eq("ties keep index order", rank("zoom", [{ id: "a", title: "Zoom" }, { id: "b", title: "Zoom" }]).map((r) => r.e.id), ["a", "b"]);
eq("recent entry ranks up", rank("rename", entries, ["cmd:pane.rename:{}"])[0].e.title, "Rename pane");
eq("a used row goes before a leading one", rank("split", entries, ['cmd:pane.split:{"direction":"down"}'])[0].e.title, "Split pane down");
finish();
