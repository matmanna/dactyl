// run: node clients/linux/tools/test-palette-match.mjs
import { rank, scoreText } from "../mods/dactyl-palette/match.js";
import { COMMANDS, SECTION_TOPICS, SETTINGS, aliasesFor, topicsIn } from "../mods/dactyl-palette/catalog.js";

const entries = [];
const add = (e) => entries.push({ ...e, aliases: aliasesFor(e.topics, e.words) });

for (const [id, title, words] of [["s1", "dactyl", ["main", "dactyl"]], ["s2", "website", ["redesign", "site"]], ["s3", "notes", []]]) {
  add({ id: `space:${id}`, scope: "place", title, where: "sessions", topics: ["session"], words });
}
add({ id: "tab:t1", scope: "place", title: "dactyl / server", where: "sessions / tab", topics: [], words: ["npm run dev", "node"] });
add({ id: "tab:t2", scope: "place", title: "dactyl / claude", where: "sessions / tab", topics: [], words: ["claude code"] });
add({ id: "machine:buildbox", scope: "place", title: "New session on buildbox", where: "machines", topics: ["machine", "session"], words: [] });
for (const [name, args, title, where, topics, words, boost = 0] of COMMANDS) {
  add({ id: `cmd:${name}:${JSON.stringify(args)}`, scope: "command", title, where: `commands / ${where}`, topics, words: words.split(","), boost });
}
add({ id: "settings:open", scope: "command", title: "Open settings", where: "commands / app", topics: ["settings"], words: ["preferences"] });
for (const section of ["appearance", "layout", "terminal", "notifications", "keyboard", "machines", "about"]) {
  add({ id: `settings:${section}`, scope: "command", title: `Settings: ${section}`, where: "commands / app", topics: ["settings", ...(SECTION_TOPICS[section] ?? [])], words: [section], boost: -20 });
}
add({ id: "cmd:layout.toggle:sidebar", scope: "command", title: "Toggle sidebar", where: "commands / layout", topics: ["sidebar"], words: ["hide", "show"] });
for (const [mod, title, words] of [
  ["dactyl-telemetry", "Telemetry: turn on or off", "usage data share privacy analytics"],
  ["dactyl-core-switch", "Switch core", "herdr-core dactyl-core hc backend server"],
  ["dactyl-ports", "Forward a port", "tunnel localhost"],
]) {
  add({ id: `cmd:mod.open:${mod}`, scope: "command", title, where: `mods / ${mod}`, topics: topicsIn(`${title} ${words}`), words: [...words.split(" "), mod] });
}
for (const s of SETTINGS) {
  add({ id: `set:${s.key}`, scope: "setting", scopes: s.where === "look" ? ["setting", "look"] : ["setting"], title: s.title, where: `settings / ${s.where}`, topics: s.topics ?? [], words: (s.words ?? "").split(",") });
}
add({ id: "opt:pane_gaps", scope: "setting", title: "Pane gaps", where: "settings / Dactyl Glass layout", topics: [], words: ["space between split panes."] });
add({ id: "set:dactyl.sidebar.mode", scope: "setting", title: "Sidebar activity view", where: "settings / sidebar", topics: ["sidebar"], words: ["agents", "status", "studio"] });
add({ id: "set:resume-rules", scope: "setting", title: "Resume rules: open config file", where: "settings / dactyl-core", topics: ["resume", "settings", "core"], words: ["config.toml"] });
for (const [name, light] of [["Dactyl", false], ["Dactyl Light", true], ["Dactyl Night", false], ["Dactyl Black", false], ["Dactyl Catppuccin Mocha", false]]) {
  add({ id: `theme:${name}`, scope: "look", title: `Theme: ${name}`, where: "look / theme", topics: ["theme"], words: [light ? "light" : "dark"] });
}
add({ id: "look:glass", scope: "look", title: "Toggle glass", where: "look / window", topics: ["layout", "theme"], words: ["glass", "translucent"] });

// [query, title expected first, or a list where any may be first, then titles that must be in the top 6]
const cases = [
  ["new tab", "New tab"],
  ["nt", "New tab"],
  ["ns", "New session"],
  ["spr", "Split pane right"],
  ["split", ["Split pane right", "Split pane down"], ["Split pane right", "Split pane down"]],
  ["font size", "Terminal font size", ["Zoom", "Zoom in", "Zoom out"]],
  ["text size", ["Zoom", "Zoom in", "Terminal font size"], ["Zoom", "Zoom in", "Zoom out", "Terminal font size"]],
  ["zoom", "Zoom", ["Zoom in", "Zoom out", "Zoom pane"]],
  ["theme", "Theme: Dactyl", ["Theme: Dactyl Night"]],
  ["colour", ["Appearance", "Theme: Dactyl"], ["Theme: Dactyl Light"]],
  ["color", ["Appearance", "Theme: Dactyl"], []],
  ["dark", ["Appearance", "Theme: Dactyl"], ["Theme: Dactyl Night"]],
  ["telemetry", "Telemetry: turn on or off", ["Herdr usage data", "Settings: about"]],
  ["privacy", "Telemetry: turn on or off", ["Herdr usage data", "Settings: about"]],
  ["resume", "Resume rules: open config file", ["Restart Dactyl"]],
  ["restart", "Restart Dactyl", ["Restart to update", "Resume rules: open config file"]],
  ["relaunch", ["Restart Dactyl", "Resume rules: open config file"], ["Restart Dactyl"]],
  ["notifications", ["Alert sounds", "Settings: notifications"], ["Alert sounds", "Settings: notifications"]],
  ["toast", ["Alert sounds", "Settings: notifications"], []],
  ["ligatures", "Font ligatures"],
  ["setings", "Open settings", []],
  ["telemtry", "Telemetry: turn on or off"],
  ["sidbar", ["Toggle sidebar", "Sidebar activity view"], ["Toggle sidebar"]],
  ["website", "website"],
  ["@dact", "dactyl", ["dactyl / server", "dactyl / claude"]],
  ["claude", "dactyl / claude"],
  [">close", "Close tab", ["Close pane", "Close session", "Close window"]],
  ["#font", "Font ligatures", ["Terminal font", "Interface font", "Terminal font size"]],
  [":night", "Theme: Dactyl Night"],
  [":glass", "Toggle glass"],
  ["port", "Forward a port"],
  ["tunnel", "Forward a port"],
  ["buildbox", "New session on buildbox"],
  ["ssh", ["Switch session or machine", "Add remote host", "New session on buildbox", "Settings: machines"], []],
  ["gaps", "Pane gaps"],
  ["scroll speed", "Terminal scroll speed"],
  ["core", ["Switch core", "Update core"], []],
  ["qqqq", null],
];

let failed = 0;
const pad = (s, n) => String(s).padEnd(n);
console.log(`${pad("query", 16)}${pad("first result", 34)}${pad("next", 62)}ok`);
for (const [query, first, also = []] of cases) {
  const got = rank(query, entries).map((r) => r.e.title);
  const firstOk = first === null ? got.length === 0 : (Array.isArray(first) ? first : [first]).includes(got[0]);
  const ok = firstOk && also.every((t) => got.slice(0, 6).includes(t));
  if (!ok) failed++;
  console.log(`${pad(query, 16)}${pad(got[0] ?? "(nothing)", 34)}${pad(got.slice(1, 4).join(" | "), 62)}${ok ? "yes" : "NO"}`);
}

const checks = [
  ["prefix beats word start", scoreText("tab", "Tab one").score > scoreText("tab", "New tab").score],
  ["word start beats acronym", scoreText("n", "New tab").score > scoreText("nt", "New tab").score],
  ["acronym beats subsequence", scoreText("nt", "New tab").score > scoreText("nb", "New tab").score],
  ["highlight marks matched letters", JSON.stringify(scoreText("nt", "New tab").hits) === "[0,4]"],
  ["scattered letters do not match", scoreText("xyz", "New tab") === null],
  ["ties keep index order", rank("zoom", [{ id: "a", title: "Zoom" }, { id: "b", title: "Zoom" }]).map((r) => r.e.id).join("") === "ab"],
  ["recent entry ranks up", rank("close", entries, ["cmd:pane.close:{}"])[0].e.title === "Close pane"],
];
for (const [name, ok] of checks) {
  if (!ok) failed++;
  console.log(`${pad(name, 50)}${ok ? "yes" : "NO"}`);
}

const many = Array.from({ length: 20 }, () => entries).flat();
const t0 = performance.now();
for (const q of ["s", "se", "set", "sett", "setti", "settin", "setting", "settings"]) rank(q, many);
console.log(`8 keystrokes over ${many.length} entries: ${(performance.now() - t0).toFixed(1)} ms (index here: ${entries.length} entries)`);
process.exit(failed ? 1 : 0);
