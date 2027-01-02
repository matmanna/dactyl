import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import {
  theme, themes, run, closeOverlay, props, commands, keys, spaces, machines, panes, terminals, layout, layouts,
  layoutOptions, settings, telemetry, fonts, shared, setShared, appHome, home, exec, readTextFile, writeTextFile,
  notify, checking, agents, updates, focused,
} from "herdr";
import { WELCOME } from "./dactyl-welcome.js";
import { newField, field } from "./dactyl-field.js";
import { ListBar } from "./dactyl-scrollbar.js";
import { tile, paneProgram, asBlock, watchUserPrograms, placedLabel, tabTip } from "./dactyl-icons.js";
import { rank, parseQuery } from "./dactyl-match.js";
import { eachOnce, folderName, folderNow, paneLabel, pageState } from "./dactyl-bar.js";
import { onWindows, listFolder } from "./dactyl-host.js";
import { native } from "./dactyl-paths.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { askClose, isClose } from "./dactyl-close.js";
import { Elastic } from "./dactyl-scroll.js";
import { themeGroup, themeLabel, themeTitle, MORE, IMPORTED } from "./dactyl-themes.js";
import { LOOKS, paletteOf, seeThrough } from "./dactyl-look.js";
import { escButton } from "./dactyl-button.js";
import { wear, shownTheme } from "./dactyl-wear.js";
import { formatChord, presetKeys } from "./dactyl-shortcut.js";
import { titleWithHits } from "./dactyl-hits.js";
import { SECTIONS, openSettings } from "./dactyl-open-settings.js";
import { REVEALS, canReveal } from "./dactyl-reveal.js";
import { COMMANDS, HIDDEN, LEADS, KEYED, FOREIGN_LAYOUTS, SECTION_TOPICS, SECTION_WORDS, OPTION_WORDS, SETTINGS, SETTING_ROWS, aliasesFor, topicsIn, readSetting, writeSetting, valueLabel, same } from "./catalog.js";
import { askRename } from "./dactyl-rename.js";
import { Appear } from "./dactyl-motion.js";
import { BACK_CONTEXT, bindTabs, onBack, onTab } from "./dactyl-tabs.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { blocks, problem, loadBlocks, openBlock, askOptions, openProblem } from "./dactyl-blockopen.js";
import { shortReason, restartable } from "./dactyl-blocks.js";
import { layersOf, asFloats } from "./dactyl-layers.js";
import { takers } from "./dactyl-into.js";
import { nameOf, paneName } from "./dactyl-pull.js";
import { move } from "./dactyl-moves.js";
import { FLOATS } from "./dactyl-float.js";
import { UNDO } from "./dactyl-extra.js";
import { listed, placeOf, loadList, setLayer, RUN_ACTION, RUN_KEY } from "./dactyl-rexkeys.js";
import { plugins, loadPlugins } from "./dactyl-plugins.js";
import { fitWidth, fitRows } from "./dactyl-fit.js";
import { copiedSelection } from "./dactyl-copied.js";

const WIDTH = 620;
const SHOWN = 10;
const ROW_H = 32;
const HEAD_H = 26;
const GROUPS = ["Recent", "Sessions", "Blocks", "Actions", "Machines", "Commands", "Look", MORE, IMPORTED, "Settings", "Mods"];
const SCOPE_HINT = "> commands    @ sessions and tabs    # settings    : themes";
const RECENT_MAX = 12;
// the right column, by the word a command of the catalog has
const PLACES = { tab: "Tabs", pane: "Panes", session: "Sessions", terminal: "Terminal", agent: "Agents", layout: "Layout", window: "Window", app: "Dactyl", machines: "Machines" };
const ORDER = [...new Set(Object.values(PLACES))];
const placed = (e) => ORDER.indexOf(e.where) + 1 || ORDER.length + 1;

const recentFile = () => `${appHome()}/dactyl/palette-recent.json`;
const settingsFile = () => `${appHome()}/settings.json`;
const resumeConfig = () => `${home()}/.config/dactyl-core/config.toml`;

// what one open read from disk, kept so the next open draws at once
const cache = { mods: null, modNames: null, person: null, recent: [], recentRaw: null, layoutTitles: {}, hasResume: false, grouped: {} };

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const sorted = (value) => JSON.stringify(value, (_k, v) => (isObject(v) ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, v[k]])) : v));
const actionId = (name, args) => `cmd:${name}:${sorted(args ?? {})}`;
const titleCase = (s) => s.replace(/[-_]+/g, " ").replace(/(^|\s)([a-z])/g, (_m, a, b) => a + b.toUpperCase());

async function loadDisk() {
  const root = appHome();
  await loadList();
  try {
    cache.recentRaw = await readTextFile(recentFile());
    const list = JSON.parse(cache.recentRaw ?? "{}").recent;
    cache.recent = Array.isArray(list) ? list.filter((x) => typeof x === "string").slice(0, RECENT_MAX) : [];
  } catch {
    cache.recent = [];
  }
  try {
    const person = JSON.parse((await readTextFile(settingsFile())) ?? "{}");
    cache.person = isObject(person) ? person : null;
  } catch {
    cache.person = null;
  }
  let names = [];
  try {
    names = (onWindows() ? (await listFolder(`${root}\\mods`)).map((x) => x.name)
      : (await exec("ls", ["-1", `${root}/mods`], { timeout: 5000 })).stdout.split("\n")).filter((n) => n && !n.startsWith("."));
  } catch {}
  if (!names.length) {
    try { names = JSON.parse((await readTextFile(`${root}/seen.json`)) ?? "[]"); } catch {}
  }
  const found = [];
  const present = new Set();
  const titles = {};
  for (const mod of names) {
    let text = null;
    try { text = await readTextFile(`${root}/mods/${mod}/mod.json`); } catch {}
    if (text === null) continue;
    present.add(mod);
    try {
      const json = JSON.parse(text);
      if (typeof json.title === "string" && json.title.trim()) titles[mod] = json.title.trim();
      for (const p of Array.isArray(json.palette) ? json.palette : []) if (isObject(p)) found.push({ ...p, mod });
    } catch {}
  }
  try {
    // the person's own page tools: dactyl page tool
    const files = await exec("sh", ["-c", 'ls -1 "${XDG_CONFIG_HOME:-$HOME/.config}/dactyl/page-tools"'], { timeout: 5000 });
    for (const [, name] of files.stdout.matchAll(/^([a-z0-9][a-z0-9_-]{0,63})\.js$/gm)) {
      if (name === "pick" || name === "screenshot") continue;
      const title = name.replace(/[-_]+/g, " ").replace(/^./, (c) => c.toUpperCase());
      found.push({ title, command: `dactyl-topbar.page_tool:${name}`, group: "Page tools", words: "browser web page tool", mod: "dactyl-topbar" });
    }
  } catch {}
  cache.modNames = present;
  cache.modTitles = titles;
  cache.mods = found;
  const layoutTitles = {};
  for (const name of layouts()) {
    try {
      const title = JSON.parse((await readTextFile(`${root}/layouts/${name}.json`)) ?? "{}").title;
      if (typeof title === "string" && title.trim()) layoutTitles[name] = title.trim();
    } catch {}
  }
  cache.layoutTitles = layoutTitles;
  try { cache.grouped = JSON.parse((await readTextFile(`${root}/dactyl/groups.json`)) ?? "{}").of ?? {}; } catch { cache.grouped = {}; }
  try { cache.hasResume = (await readTextFile(resumeConfig())) !== null; } catch { cache.hasResume = false; }
}

async function saveSettings(edit) {
  let error;
  for (let attempt = 0; attempt < 3; attempt++) {
    let raw, person;
    try {
      raw = await readTextFile(settingsFile());
      person = raw ? JSON.parse(raw) : {};
    } catch {
      return "settings.json has errors, so nothing was saved";
    }
    if (!isObject(person)) return "settings.json has errors, so nothing was saved";
    try {
      edit(person);
      await writeTextFile(settingsFile(), JSON.stringify(person, null, 2) + "\n", raw);
      cache.person = person;
      return null;
    } catch (e) {
      error = e;
    }
  }
  return `Not saved: ${error?.message ?? error}`;
}

async function remember(id) {
  cache.recent = [id, ...cache.recent.filter((r) => r !== id)].slice(0, RECENT_MAX);
  if (checking()) return;
  try {
    const text = JSON.stringify({ recent: cache.recent }, null, 2) + "\n";
    await writeTextFile(recentFile(), text, cache.recentRaw);
    cache.recentRaw = text;
  } catch {
    try { cache.recentRaw = await readTextFile(recentFile()); } catch {}
  }
}

function boundKeys() {
  const out = new Map();
  const all = keys();
  const first = presetKeys();
  const listed = [...all.filter((k) => k.section === "global"), ...all.filter((k) => k.section === "terminal")];
  for (const { keys: chord, action } of [...listed.filter((k) => first.has(k.keys)), ...listed.filter((k) => !first.has(k.keys))]) {
    if (typeof action !== "string") continue;
    let id = action;
    if (action.startsWith("{")) {
      try {
        const { command, args = {} } = JSON.parse(action);
        id = actionId(command, args);
      } catch {}
    }
    if (!out.has(id)) out.set(id, chord);
  }
  return out;
}

function keyFor(bound, name, args) {
  const names = Object.keys(args ?? {});
  const plain = names.length === 0 ? name : names.length === 1 && ["string", "number"].includes(typeof args[names[0]]) ? `${name}:${args[names[0]]}` : null;
  const id = actionId(name, args);
  return (plain && bound.get(plain)) ?? bound.get(id) ?? bound.get(KEYED[id]) ?? "";
}

function layoutNodeIds(node, out = new Set()) {
  if (Array.isArray(node)) node.forEach((n) => layoutNodeIds(n, out));
  else if (isObject(node)) {
    if (typeof node.id === "string") out.add(node.id);
    Object.values(node).forEach((n) => layoutNodeIds(n, out));
  }
  return out;
}

// app.theme stores the theme for its half; appearance decides which half shows
function setAppearance(value) {
  return saveSettings((p) => {
    if (value) p.appearance = value;
    else delete p.appearance;
  });
}

const hasTopbar = () => JSON.stringify(layout() ?? {}).includes('"dactyl-topbar"');

// commands with nothing to act on now, by the start of their names
function idle() {
  const space = spaces().find((s) => s.active);
  const tab = space?.tabs?.find((t) => t.active)?.id;
  const inTab = new Set(panes().filter((p) => p.tab === tab).map((p) => p.terminal));
  const options = layoutOptions() ?? {};
  const out = [];
  if (!hasTopbar()) out.push("dactyl-topbar.");
  if (!terminals().some((t) => inTab.has(t.address) && pageState(t))) out.push("dactyl-topbar.page_");
  if (!(shared(FLOATS) ?? []).length && !asFloats(terminals(), tab).length) out.push("dactyl-topbar.float_min");
  if (!updates()?.app?.ready) out.push("dactyl-topbar.relaunch_idle");
  if (!canReveal("bar", options)) out.push("dactyl-topbar.reveal_bar");
  if (!canReveal("headers", options)) out.push("dactyl-topbar.reveal_headers");
  if (!shared(UNDO)?.length) out.push("dactyl-topbar.undo_close");
  if (!cache.grouped[space?.id]) out.push("dactyl-topbar.group_menu");
  if (!tab || !takers({ tab }).length) out.push("dactyl-topbar.tab_to_session");
  if (!takers({ pane: focused()?.pane }).length) out.push("dactyl-topbar.pane_to_session");
  if (!agents().length) out.push("agent.");
  if (!listed().actions.length) out.push("mod.open:dactyl-scripts");
  return out;
}

function placeEntries(list) {
  const all = panes().map(asBlock);
  // the welcome page has its command, which also plays the opening
  const page = (tab) => all.some((p) => p.tab === tab.id && p.mod === WELCOME) && all.every((p) => p.tab !== tab.id || p.mod === WELCOME);
  const byTab = Map.groupBy(all, (p) => p.tab);
  for (const s of eachOnce(spaces())) {
    const tabs = (s.tabs ?? []).filter((t) => !page(t));
    if (!tabs.length && s.tabs?.length) continue;
    const words = [s.branch, folderName(folderNow(s, byTab)), s.machine];
    const shown = tabs.find((t) => t.active) ?? tabs[0];
    const lead = (tab) => {
      const mine = all.filter((p) => p.tab === tab?.id && !p.mod);
      return { mine, pane: mine.find((p) => p.focused) ?? mine[0] };
    };
    const describe = (mine) => mine.flatMap((p) => [p.name, p.title, p.program?.name, folderName(p.cwd), p.branch]);
    const first = lead(shown);
    list.push({
      id: `space:${s.id}`, scope: "place", group: "Sessions", title: s.name || "session",
      where: "Sessions", value: s.machine ?? "", topics: ["session"], boost: -5,
      words: [...words, ...(tabs.length === 1 ? describe(first.mine) : [])],
      program: first.pane ? paneProgram(first.pane) : null, icon: true,
      steps: [["space.select", { id: s.id }]],
    });
    for (const t of tabs) {
      const { mine, pane } = lead(t);
      const go = [["space.select", { id: s.id }], ["tab.select", { id: t.id }]];
      if (s.tabs.length > 1) {
        list.push({
          id: `tab:${t.id}`, scope: "place", group: "Sessions", title: `${s.name || "session"} / ${placedLabel(t, pane) ?? (t.name || "tab")}`,
          where: "Tabs", value: tabTip(t, pane) ?? "", topics: [], words: [...describe(mine), placedLabel(t, pane)],
          program: pane ? paneProgram(pane) : null, icon: true, steps: go,
        });
      }
      if (mine.length < 2) continue;
      for (const p of mine) {
        list.push({
          id: `pane:${p.pane}`, scope: "place", group: "Sessions", title: paneLabel(p),
          where: "Panes", value: `${s.name || "session"} / ${t.name || "tab"}`, topics: [], words: [p.program?.name, folderName(p.cwd), p.branch],
          program: paneProgram(p), icon: true, steps: [...go, ["pane.focus", { pane: p.pane }]],
        });
      }
    }
  }
  for (const m of machines()) {
    if (!m.name || m.layout === "unavailable") continue;
    list.push({
      id: `machine:${m.name}`, scope: "place", group: "Machines", title: `New session on ${m.name}`,
      where: "Machines", topics: ["machine", "session"], words: [], boost: -5, steps: [["space.new", { machine: m.name }]],
    });
  }
}

function commandEntries(list, bound) {
  const known = new Map(commands().map((c) => [c.name, c]));
  const named = new Set();
  for (const [name, args, title, where, topics, words, boost = 0] of COMMANDS) {
    named.add(name);
    if (!known.has(name)) continue;
    if (name === "mod.open" && cache.modNames && !cache.modNames.has(args.name)) continue;
    list.push({
      id: actionId(name, args), scope: "command", group: name === "mod.open" && where === "machines" ? "Machines" : "Commands",
      title, where: PLACES[where], topics, words: words.split(","), boost, key: keyFor(bound, name, args), steps: [[name, args]],
    });
  }
  const nodes = layoutNodeIds(layout());
  for (const [id, title, words] of [["sidebar", "Toggle sidebar", "hide,show"], ["panel", "Toggle files and changes panel", "git,diff,hide,show"]]) {
    if (!known.has("layout.toggle") || !nodes.has(id)) continue;
    const args = { id };
    list.push({
      id: actionId("layout.toggle", args), scope: "command", group: "Commands", title, where: "Layout",
      topics: id === "sidebar" ? ["sidebar"] : [], words: words.split(","), key: keyFor(bound, "layout.toggle", args),
      steps: [id === "sidebar" && String(shared("layout")).startsWith("dactyl") ? ["dactyl-topbar.layout", {}] : ["layout.toggle", args]],
    });
  }
  for (const c of known.values()) {
    if (named.has(c.name) || HIDDEN.has(c.name) || c.args.some((a) => a.required)) continue;
    const [noun, verb = ""] = c.name.split(".");
    const title = `${verb.replace(/_/g, " ")} ${noun}`.trim().replace(/^./, (ch) => ch.toUpperCase());
    list.push({
      id: actionId(c.name, {}), scope: "command", group: "Commands", title, where: PLACES[noun === "space" ? "session" : noun] ?? titleCase(noun),
      topics: topicsIn(title), words: [c.about], key: keyFor(bound, c.name, {}), steps: [[c.name, {}]],
    });
  }
  return known;
}

function modEntries(list, bound, known) {
  const have = new Set(list.map((e) => e.id));
  const claimed = new Set(["dactyl-topbar.activity", ...Object.values(KEYED)]);
  const add = (mod, name, args, title, words, group) => {
    const id = actionId(name, args);
    if (have.has(id)) return;
    have.add(id);
    const text = `${title} ${words}`;
    const own = mod.startsWith("dactyl-");
    list.push({
      id, scope: "command", group: own ? "Commands" : "Mods", title, where: group || (own ? "Dactyl" : cache.modTitles?.[mod] || "Mods"),
      topics: topicsIn(text), words: [...String(words).split(/[\s,]+/), mod], key: keyFor(bound, name, args), steps: [[name, args]],
    });
  };
  for (const p of cache.mods ?? []) {
    if (typeof p.title !== "string" || !p.title.trim() || typeof p.command !== "string") continue;
    const args = p.args ?? {};
    if (!isObject(args)) continue;
    const c = known.get(p.command);
    if (c) {
      if (c.args.some((a) => a.required && args[a.name] == null)) continue;
      if (p.command === "mod.open" && !cache.modNames?.has(args.name)) continue;
    } else if (p.command.split(".")[0] !== p.mod || Object.keys(args).length) {
      continue;
    }
    claimed.add(p.command);
    add(p.mod, p.command, args, p.title.trim(), typeof p.words === "string" ? p.words : "", typeof p.group === "string" && p.group !== "Recent" ? p.group.trim() : "");
  }
  for (const action of bound.keys()) {
    const at = action.indexOf(".");
    if (at < 1 || action.includes(":") || action.startsWith(RUN_KEY) || action.startsWith(RUN_ACTION) || known.has(action) || claimed.has(action)) continue;
    const mod = action.slice(0, at);
    if (!cache.modNames?.has(mod)) continue;
    add(mod, action, {}, `${cache.modTitles?.[mod] ?? titleCase(mod)}: ${action.slice(at + 1).replace(/[-_]+/g, " ")}`, "", "");
  }
}

function settingEntries(list, bound) {
  const person = cache.person ?? {};
  const live = settings() ?? {};
  for (const spec of SETTINGS) {
    let now = readSetting(person, spec.key);
    if (now === undefined) now = spec.def;
    if ("off" in spec) now = now !== spec.off;
    if (spec.key === "telemetry") now = telemetry()?.setting ?? now;
    if (spec.key === "zoom" && typeof live.zoom === "number") now = live.zoom;
    list.push({
      id: `set:${spec.key}`, scope: "setting", scopes: spec.where === "look" ? ["setting", "look"] : ["setting"], group: "Settings",
      title: spec.title, where: "Settings", topics: spec.topics ?? [], words: (spec.words ?? "").split(","),
      value: valueLabel(spec, now), boost: spec.boost, spec, now,
    });
  }
  const shown = layout();
  const name = shared("layout");
  const active = layoutOptions() ?? {};
  for (const [key, option] of Object.entries(isObject(shown?.options) ? shown.options : {})) {
    if (!isObject(option) || !name || REVEALS.includes(key)) continue;
    const label = typeof option.label === "string" && option.label.trim() ? option.label.trim() : titleCase(key);
    const base = {
      id: `opt:${name}:${key}`, scope: "setting", group: "Settings", title: label, where: "Settings",
      topics: topicsIn(label), words: [option.description ?? "", key.replace(/_/g, " "), ...(OPTION_WORDS[key] ?? [])],
    };
    if (option.kind === "switch") {
      list.push({ ...base, value: active[key] ? "on" : "off", option: { layout: name, key, values: [{ value: !active[key] }] } });
    } else if (option.kind === "choice" && Array.isArray(option.choices)) {
      const values = option.choices.filter(isObject).map((c) => ({ value: c.value, label: String(c.label ?? c.value) }));
      const current = values.find((c) => c.value === active[key]);
      list.push({ ...base, value: current?.label ?? "", option: { layout: name, key, values, current: active[key] } });
    }
  }
  list.push({
    id: "set:dactyl.sidebar.mode", scope: "setting", group: "Settings", title: "Agent activity", where: "Agents",
    topics: ["sidebar"], words: ["agents", "status", "studio", "sidebar activity view"], key: bound.get("dactyl-topbar.activity") ?? "",
    steps: [["dactyl-topbar.activity", {}]],
  });
  for (const [section, row, title, words] of SETTING_ROWS) list.push({
    id: `row:${row}`, scope: "setting", group: "Settings", title, where: "Settings", topics: [], words: words.split(","), boost: -15,
    fn: () => { openSettings(section, undefined, { row }); },
  });
  if (cache.hasResume) {
    list.push({
      id: "set:resume-rules", scope: "setting", group: "Settings", title: "Scrollback and restore file", where: "Settings",
      topics: ["resume", "core"], words: ["config.toml", "restore screen", "resume rules open config file", "history"], boost: -20,
      steps: [["terminal.open", { name: "resume rules", argv: onWindows() ? ["notepad", native(resumeConfig())] : ["sh", "-c", 'exec ${VISUAL:-${EDITOR:-vi}} "$1"', "sh", resumeConfig()] }]],
    });
  }
}

function screenEntries(list, bound) {
  const add = (section, title, words, boost) => list.push({
    id: `settings:${section ?? "open"}`, scope: "command", group: "Commands", title, where: "Settings", topics: ["settings", ...(SECTION_TOPICS[section] ?? [])], words, boost,
    key: section ? "" : keyFor(bound, "mod.open", { name: "dactyl-settings" }), fn: () => { openSettings(section); },
  });
  add(undefined, "Open settings", ["preferences"], 0);
  for (const [section, label] of SECTIONS) if (section !== "blocks" || blocks().length || plugins()) add(section, `Settings: ${label}`, [section, ...(SECTION_WORDS[section] ?? [])], -20);
  for (const b of blocks()) {
    if (!b.settings?.length) continue;
    list.push({
      id: `settings:block:${b.flavor}`, scope: "command", group: "Commands", title: `Settings: ${b.title}`, where: "Settings", topics: ["settings", "blocks"],
      words: ["block", "options", `${b.title} settings`, ...b.settings.flatMap((f) => [f.label, ...(f.names ?? [])])], boost: -20, key: "", fn: () => { openSettings("blocks", b.flavor); },
    });
  }
}

function lookEntries(list) {
  const shown = paletteOf(shownTheme() ?? "");
  for (const x of themes()) {
    if (!x.name.startsWith("dactyl") || paletteOf(x.name) !== x.name) continue;
    const group = themeGroup(x.name);
    list.push({
      id: `theme:${x.name}`, scope: "look", group: group ?? "Look", extra: Boolean(group), title: `Theme: ${group ? themeTitle(x.name) : themeLabel(x.name)}`, where: "Themes",
      topics: ["theme"], words: [x.light ? "light" : "dark", x.name], value: x.name === shown ? "current" : "",
      fn: async () => { wear({ pick: x.name }); return setAppearance(x.light ? "light" : "dark"); },
    });
  }
  const shownLayout = shared("layout");
  const have = new Set(layouts());
  if (LOOKS.every((n) => have.has(n))) {
    const glassOn = (shownLayout === "dactyl-glass" || shownLayout === "dactyl-frost") && seeThrough(theme());
    const blurOn = glassOn ? shownLayout === "dactyl-glass" : shared("dactyl.glass.blur") !== false;
    list.push({
      id: "look:glass", scope: "look", group: "Look", title: "Glass window", where: "Settings", topics: ["layout", "theme"],
      words: ["toggle glass", "translucent", "transparent", "opacity", "see through", "frost", "blur"], value: glassOn ? "on" : "off",
      fn: async () => wear({ look: glassOn ? "dactyl" : blurOn ? "dactyl-glass" : "dactyl-frost" }),
    });
    if (glassOn) list.push({
      id: "look:blur", scope: "look", group: "Look", title: "Blur behind the glass", where: "Settings", topics: ["layout", "theme"],
      words: ["toggle blur", "frost", "background"], value: blurOn ? "on" : "off",
      fn: async () => { setShared("dactyl.glass.blur", !blurOn); wear({ look: blurOn ? "dactyl-frost" : "dactyl-glass" }); },
    });
  }
  // a layout of the person's own that was made from Dactyl's still has its top bar
  if (have.has("dactyl") && !LOOKS.includes(shownLayout) && !hasTopbar()) list.push({
    id: "layout:back", scope: "look", scopes: ["command", "look"], group: "Look", title: "Back to Dactyl's layout", where: "Layout",
    topics: ["layout"], words: ["return", "restore", "next layout"], boost: 40, steps: [["layout.switch", { name: "dactyl" }]],
  });
  for (const name of layouts()) {
    if (FOREIGN_LAYOUTS.includes(name) || (LOOKS.includes(name) && LOOKS.every((n) => have.has(n)))) continue;
    list.push({
      id: `layout:${name}`, scope: "look", group: "Look", title: `Layout: ${cache.layoutTitles[name] ?? titleCase(name)}`, where: "Layout",
      topics: ["layout"], words: [name], boost: -60, value: name === shownLayout ? "current" : "", steps: [["layout.switch", { name }]],
    });
  }
}

function blockEntries(list, where) {
  for (const b of blocks()) {
    const again = restartable(b);
    list.push({
      id: `block:${b.flavor}`, scope: "command", group: "Blocks", title: `${again ? "Restart" : "Open"} ${b.title}`, where: "Blocks",
      topics: [], words: ["block", "new pane", b.flavor, b.plugin, b.about], value: b.reason ? (again ? shortReason(b) : `Unavailable: ${shortReason(b).toLowerCase()}`) : "",
      fn: () => openBlock(b, where), options: b.reason ? null : () => askOptions(b, where),
    });
  }
  const wrong = problem();
  if (wrong) list.push({
    id: "block:problem", scope: "command", group: "Blocks", title: `${wrong.file} has an error`, where: "Blocks",
    topics: [], words: ["block", "open file", "config", "lua"], value: wrong.line, fn: openProblem,
  });
}

// a key set by init.lua is written as its binding, one set elsewhere as the action
function actionEntries(list, bound) {
  const { actions, bindings } = listed();
  for (const a of actions) {
    const keys = bindings.filter((b) => b.action === a.name && !b.mode).map((b) => bound.get(b.command));
    list.push({
      id: `action:${a.name}`, scope: "command", group: "Actions", title: a.title, where: placeOf(a),
      topics: [], words: [a.name, a.description, ...String(a.keywords ?? "").split(/[\s,]+/)].filter(Boolean),
      key: keys.find(Boolean) ?? bound.get(RUN_ACTION + a.name) ?? "", steps: [[RUN_ACTION + a.name, {}]],
    });
  }
}

function layerEntries(list) {
  for (const l of layersOf(terminals())) {
    if (l.state !== "minimized") continue;
    const t = terminals().find((x) => x.address === l.terminals[0]);
    list.push({
      id: `layer:${l.id}`, scope: "place", group: "Sessions", title: `Show ${t?.labels?.["rex.label"] || t?.name || t?.program?.name || "floating pane"}`, where: "Panes",
      topics: [], words: ["float", "minimized", "restore"], key: "", fn: (cx) => { setLayer(l, "normal", cx); },
    });
  }
}

function pluginEntries(list) {
  const now = plugins();
  if (!now) return;
  const add = (id, title, more, words = [], value = "") => list.push({
    id: `plugin:${id}`, scope: "command", group: "Blocks", title, where: "Blocks", topics: ["blocks"], words: ["plugin", ...words], value, boost: -10,
    fn: () => { openSettings("blocks", undefined, more); },
  });
  add("add", "Add plugin", { plugin: "add" }, ["install", "github", "link", "extension", "addon"]);
  for (const p of now.plugins) {
    add(`update:${p.name}`, `Update ${p.name}`, { plugin: p.name, press: "commit" }, ["upgrade", "version"], p.error ? "Did not load" : "");
    add(`remove:${p.name}`, `Remove ${p.name}`, { plugin: p.name, press: "remove" }, ["uninstall", "delete"]);
  }
}

function buildIndex(where) {
  const bound = boundKeys();
  const list = [];
  placeEntries(list);
  const known = commandEntries(list, bound);
  modEntries(list, bound, known);
  settingEntries(list, bound);
  screenEntries(list, bound);
  lookEntries(list);
  blockEntries(list, where);
  actionEntries(list, bound);
  layerEntries(list);
  pluginEntries(list);
  const dead = idle();
  const acts = list.filter((e) => {
    const [name, args] = e.steps?.[0] ?? [];
    return !name || !dead.some((d) => (name === "mod.open" ? `${name}:${args.name}` : name).startsWith(d));
  });
  for (const e of acts) {
    e.aliases = aliasesFor(e.topics, e.words);
    e.leads = LEADS[e.id];
    e.keyLabel = formatChord(e.key);
  }
  return acts;
}

function choicesOf(entry) {
  if (entry.option) {
    const { layout: name, key, values, current } = entry.option;
    return values.map((c, i) => ({
      id: `c${i}`, title: c.label ?? "", value: c.value === current ? "current" : "",
      edit: (p) => {
        const all = isObject(p.layouts) ? p.layouts : {};
        p.layouts = { ...all, [name]: { ...(isObject(all[name]) ? all[name] : {}), [key]: c.value } };
      },
    }));
  }
  const spec = entry.spec;
  if (spec.kind === "font") {
    const pick = (title, value, i) => ({
      id: `c${i}`, title, value: same(entry.now, value ?? spec.def) && (value !== null || readSetting(cache.person ?? {}, spec.key) === undefined) ? "current" : "",
      edit: (p) => {
        if (value === null) delete p[spec.key];
        else p[spec.key] = value;
      },
    });
    return [pick(`Default (${spec.def})`, null, 0), ...fonts().map((f, i) => pick(f, f, i + 1))];
  }
  return spec.values.map((v, i) => ({
    id: `c${i}`, title: valueLabel(spec, v), value: same(entry.now, v) ? "current" : "", edit: (p) => writeSetting(p, spec, v),
  }));
}

// the sessions a tab or a pane can move to
function sessionPick(it) {
  const title = it.tab ? nameOf(it.tab) : paneName(panes().find((p) => p.pane === it.pane));
  const byTab = Map.groupBy(panes(), (p) => p.tab);
  return {
    entry: { id: "into", title: `Move ${title} to session` }, only: true,
    options: takers(it).map((s) => {
      const tab = s.tabs.find((t) => t.active) ?? s.tabs[0];
      const pane = panes().find((p) => p.tab === tab?.id && !p.mod);
      return { id: s.id, title: s.name || "session", value: folderName(folderNow(s, byTab)), icon: true, program: pane ? paneProgram(asBlock(pane)) : null, aliases: [s.branch].filter(Boolean), go: () => move({ ...it, into: s.id }) };
    }),
  };
}

export default class DactylPalette extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.elastic = new Elastic(null);
    this.bar = new ListBar();
    this.overlay = props()?.overlay;
    popupOpened("dactyl-palette", this.overlay);
    const start = shared("dactyl.palette.start");
    const fresh = Date.now() - Number(start?.at) < 3000;
    this.query = typeof start?.query === "string" && fresh ? start.query : "";
    // the sidebar's new session menu led here, so a block still gets a session of its own
    this.where = fresh ? start?.where : undefined;
    this.sel = 0;
    this.scroll = 0;
    this.maxScroll = 0;
    this.pick = start?.into && Date.now() - Number(start.at) < 3000 && takers(start.into).length ? sessionPick(start.into) : null;
    // used up, or the next opening would show it too
    if (this.pick || this.where) setShared("dactyl.palette.start", null);
    this.rowsFor = null;
    this.index = buildIndex(this.where);
    this.input = newField(cx, { placeholder: this.pick ? "Search sessions" : "Search commands, sessions and settings", value: this.query });
    if (this.query) this.input.set_selected_range({ start: this.query.length, end: this.query.length });
    this.input.on("change", (_e, cx) => { this.query = this.input.value(); this.sel = 0; this.scroll = 0; cx.notify(); });
    // shift or ctrl with enter asks for the row's options
    this.input.on("submit", (e, cx) => { if (!((e?.shift || e?.secondary) && this.optionsAt(this.sel))) this.runAt(this.sel, cx); });
    this.input.focus();
    bindTabs(cx);
    if (this.query && start.group) {
      this.sel = Math.max(0, this.rows().findIndex((r) => r.head === start.group));
      this.scroll = Infinity;
    }
    this.handle = cx.focus_handle();
    cx.timer.after(300, () => this.input.focus());
    watchUserPrograms(cx);
    cx.spawn(async (cx) => {
      await loadDisk();
      this.index = buildIndex(this.where);
      this.rowsFor = null;
      cx.notify();
    });
    cx.spawn(async (cx) => {
      if (!(await Promise.all([loadBlocks(), loadPlugins()])).some(Boolean)) return;
      this.index = buildIndex(this.where);
      this.rowsFor = null;
      cx.notify();
    });
  }

  close() {
    popupClosed("dactyl-palette", this.overlay);
  }

  dismiss() {
    closeOverlay(this.overlay);
  }

  escape(cx) {
    if (!this.pick || this.pick.only) return this.dismiss();
    this.pick = null;
    this.query = "";
    this.sel = 0;
    this.scroll = 0;
    this.rowsFor = null;
    this.input.set_value("");
    this.input.focus();
    cx.notify();
  }

  rows() {
    const key = `${this.pick?.entry.id ?? ""}\n${this.query}`;
    if (this.rowsFor === key) return this.cached;
    let out;
    if (this.pick) {
      out = rank(this.query.replace(/^\s*[>@#:]/, ""), this.pick.options).map((r) => ({ ...r, head: null }));
    } else {
      const { scope, q } = parseQuery(this.query);
      if (q) {
        out = rank(this.query, this.index, cache.recent).map((r) => ({ ...r, head: null }));
      } else {
        // the long theme lists wait for a search or the : scope
        const pool = rank(this.query, this.index).map((r) => r.e).filter((e) => scope || !e.extra);
        const recent = scope ? [] : cache.recent.map((id) => pool.find((e) => e.id === id)).filter(Boolean).slice(0, 5);
        const rest = GROUPS.slice(1).flatMap((g) => pool.filter((e) => e.group === g && !recent.includes(e)).sort((a, b) => (g === "Commands" ? placed(a) - placed(b) : 0)));
        out = [...recent.map((e) => ({ e, hits: [], head: "Recent" })), ...rest.map((e) => ({ e, hits: [], head: e.group }))];
      }
    }
    this.rowsFor = key;
    this.cached = out;
    return out;
  }

  // the second thing a row can do: a block's options and placement
  optionsAt(i) {
    const e = this.rows()[i]?.e;
    if (!e?.options || this.running) return false;
    this.dismiss();
    e.options();
    return true;
  }

  runAt(i, cx) {
    const e = this.rows()[i]?.e;
    if (!e) return;
    if (this.pick) {
      const entry = this.pick.entry;
      if (e.go) {
        this.dismiss();
        return e.go();
      }
      cx.spawn(async () => {
        await remember(entry.id);
        const failed = await saveSettings(e.edit);
        if (failed) notify({ title: failed, level: "error" });
        this.dismiss();
      });
      return;
    }
    const choose = e.option ? e.option.values.length > 1 : e.spec && e.spec.kind !== "toggle";
    if (choose) {
      this.pick = { entry: e, options: choicesOf(e) };
      this.query = "";
      this.sel = Math.max(0, this.pick.options.findIndex((o) => o.value === "current"));
      this.scroll = 0;
      this.rowsFor = null;
      this.input.set_value("");
      this.input.focus();
      cx.notify();
      return;
    }
    // a block takes a moment to start, and a second enter would start another
    if (this.running) return;
    this.running = true;
    cx.spawn(async (cx) => {
      await remember(e.id);
      let failed = null;
      if (e.option) failed = await saveSettings(choicesOf(e)[0].edit);
      else if (e.spec) failed = await saveSettings((p) => writeSetting(p, e.spec, !e.now));
      else if (e.fn) failed = (await e.fn(cx)) ?? null;
      if (failed) notify({ title: failed, level: "error" });
      this.dismiss();
      for (const [name, args] of e.steps ?? []) {
        if (isClose(name)) askClose(name, args);
        else if (name === "space.rename") askRename();
        else run(name, args);
        if (name === "terminal.copy") copiedSelection();
      }
    });
  }

  render() {
    const t = onPopover(theme());
    const rows = this.rows();
    const shown = fitRows(SHOWN, ROW_H, 84);
    const listH = shown * ROW_H;
    this.sel = Math.min(this.sel, Math.max(0, rows.length - 1));
    const tops = [];
    let y = 0;
    rows.forEach((r, i) => {
      const head = Boolean(r.head) && (i === 0 || r.head !== rows[i - 1].head);
      tops.push({ head, title: y, row: y + (head ? HEAD_H : 0) });
      y += (head ? HEAD_H : 0) + ROW_H;
    });
    const total = y;
    const fixed = total > listH;
    this.maxScroll = Math.max(0, total - listH);
    const at = tops[this.sel];
    if (at) {
      const from = at.head ? at.title : at.row;
      if (from < this.scroll) this.scroll = from;
      if (at.row + ROW_H > this.scroll + listH) this.scroll = at.row + ROW_H - listH;
    }
    this.scroll = Math.max(0, Math.min(this.scroll, this.maxScroll));
    // rows are placed at their edges: stacked rounded heights drift from the model when zoomed
    const place = (el, start, end) =>
      fixed ? el.absolute().left(0).right(0).top(start - this.scroll).bottom(listH - (end - this.scroll)) : el.flex_none().h(end - start);
    const visible = (start, end) => !fixed || (end > this.scroll && start < this.scroll + listH);
    const selectedBg = t.select ?? t.accent;
    const onSelected = t.accent_foreground ?? "#FFFFFF";
    const list = [];
    rows.forEach((r, i) => {
      const { head, title, row } = tops[i];
      if (head && visible(title, row)) {
        list.push(place(h_flex(), title, row).px(16).items_center().child(div().text_size(12).text_color(t.dim).child(r.head)));
      }
      if (!visible(row, row + ROW_H)) return;
      const e = r.e;
      const selected = i === this.sel;
      const quiet = selected ? onSelected : t.dim;
      list.push(
        place(h_flex(), row, row + ROW_H).id(`dp-row-${i}`).mx(8).px(10).gap(8).items_center().rounded(8)
          .when(selected, (x) => x.bg(selectedBg))
          .hover((h) => h.bg(selected ? selectedBg : t.hover))
          .on_click((_e, cx) => this.runAt(i, cx))
          .when(Boolean(e.icon), (x) => x.child(tile(e.program, 22)))
          .child(h_flex().flex_1().min_w(0).gap(8).items_center().overflow_hidden().whitespace_nowrap().text_size(13)
            .child(titleWithHits(t, e.title, r.hits, selected))
            .when(Boolean(e.value), (x) => x.child(div().min_w(0).truncate().text_size(12).text_color(quiet).child(e.value))))
          .when(Boolean(e.where), (x) => x.child(div().flex_none().text_size(12).text_color(quiet).child(e.where)))
          .when(Boolean(e.keyLabel), (x) => x.child(div().flex_none().text_size(12).text_color(quiet).child(e.keyLabel)))
          .when(selected && Boolean(e.options), (x) => x.child(
            div().id("dp-options").flex_none().px(8).py(2).rounded(6).text_size(12).text_color(onSelected)
              .hover((h) => h.bg("#00000033")).on_click((ev, cx) => { cx.stop_propagation(); this.optionsAt(i); }).child("Options")))
      );
    });
    const moveTo = (top) => {
      this.scroll = Math.max(0, Math.min(top, this.maxScroll));
      while (this.sel < rows.length - 1 && (tops[this.sel].head ? tops[this.sel].title : tops[this.sel].row) < this.scroll) this.sel++;
      while (this.sel > 0 && tops[this.sel].row + ROW_H > this.scroll + listH) this.sel--;
    };
    const under = this.pick ? this.pick.entry.title : !this.query ? SCOPE_HINT : null;
    const back = Boolean(this.pick && !this.pick.only);
    const card = onBack(this.appear.on(popupCard(t, v_flex().id("dactyl-palette"))), back, (cx) => this.escape(cx));
    return onTab(card, (by) => { if (rows.length) this.sel = (this.sel + by + rows.length) % rows.length; }, back ? BACK_CONTEXT : "").w(fitWidth(WIDTH)).pb(10)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        const k = e.key;
        if (k === "escape") {
          cx.stop_propagation();
          return this.escape(cx);
        }
        const n = rows.length;
        if (!n) return;
        if (k === "down") this.sel = Math.min(this.sel + 1, n - 1);
        else if (k === "up") this.sel = Math.max(this.sel - 1, 0);
        else if (k === "pagedown") this.sel = Math.min(this.sel + shown, n - 1);
        else if (k === "pageup") this.sel = Math.max(this.sel - shown, 0);
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(
        h_flex().id("dp-head").h(48).px(16).gap(10).items_center().flex_none()
          .child(svg("mods/dactyl-palette/search.svg").size(16).text_color(t.dim))
          .child(field(t, this.input, 15))
          .child(escButton(t, "dp-close", (cx) => this.escape(cx)).mr(-8))
      )
      .when(Boolean(under), (x) => x.child(
        h_flex().id("dp-under").h(22).px(16).items_center().flex_none()
          .child(div().text_size(12).text_color(this.pick ? t.muted : t.dim).child(under.replace(/ /g, "\u00a0")))
      ))
      .child(
        rows.length
          ? div().id("dp-rows").relative()
              .when(fixed, (el) => el.h(listH).overflow_hidden())
              .on_scroll_wheel((e, cx) => {
                moveTo(this.scroll - e.delta.y / (Number(settings()?.zoom) || 1));
                this.bar.wake(cx);
                this.elastic.push(e, { top: this.scroll, view: listH, content: this.maxScroll + listH }, cx);
                cx.notify();
              })
              .children(fixed ? this.elastic.rows([div().id("dp-pull").relative().size_full().children(list)]) : [v_flex().children(list)])
              .when(fixed, (el) => el.child(this.bar.draw("dp-bar", t, { top: this.scroll, view: listH, content: total }, moveTo)))
          : div().px(16).py(12).text_size(13).text_color(t.dim).child("No matches")
      );
  }
}
