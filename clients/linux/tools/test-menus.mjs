// run: node clients/linux/tools/test-menus.mjs
// loads the menu mods against a stand-in app that, like herdr-app, never settles
// anything a closed popup was still waiting on, so a write left behind shows up here
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { eq, finish } from "./harness.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));

const app = {};
const reset = (more = {}) => Object.assign(app, { closed: false, files: {}, ran: [], notices: [], shared: {}, props: {}, spaces: [], panes: [], terminals: [], refuse: false, options: {}, ...more });
const later = (value) => new Promise((done, fail) => setImmediate(() => { if (app.closed) return; try { done(value()); } catch (e) { fail(e); } }));
const chain = (name) => new Proxy(function () {}, {
  get: (_t, k) => (k === "then" ? undefined : chain(k)),
  apply: (_t, _self, args) => { if (name === "on_key_down") app.keyed = args[0]; return chain(); },
});

const herdr = {
  run: (name, args) => app.ran.push([name, args]),
  notify: (n) => app.notices.push(n),
  props: () => app.props,
  closeOverlay: () => { app.closed = true; },
  openOverlay: (o) => { app.opened = o; return "o1"; },
  shared: (k) => app.shared[k],
  setShared: (k, v) => { app.shared[k] = v; },
  appHome: () => "/app",
  home: () => "/home/x",
  spaces: () => app.spaces,
  panes: () => app.panes,
  terminals: () => app.terminals,
  focused: () => null,
  agents: () => [],
  theme: () => ({}),
  themes: () => [{ name: "dactyl-light", light: true, colors: {} }],
  layout: () => null,
  keys: () => [],
  window: () => null,
  settings: () => app.settings ?? {},
  layoutOptions: () => app.options ?? {},
  checking: () => false,
  readTextFile: (p) => later(() => app.files[p] ?? null),
  writeTextFile: (p, text, expected) => later(() => {
    if (app.refuse || (app.files[p] ?? null) !== expected) throw new Error("the disk said no");
    app.files[p] = text;
    return null;
  }),
  exec: (command, args) => later(() => app.exec?.(command, args) ?? { code: 0, stdout: "", stderr: "" }),
};
globalThis.herdr = herdr;
globalThis.stub = chain();

const dir = mkdtempSync(join(tmpdir(), "menus-"));
const loaded = new Map();
function load(path) {
  if (loaded.has(path)) return loaded.get(path);
  const file = join(dir, `${loaded.size}.mjs`);
  loaded.set(path, file);
  const source = readFileSync(join(root, path), "utf8").replace(/^import \{([^}]*)\} from "([^"]+)";$/gm, (_m, names, from) => {
    if (from.startsWith("./")) return `import {${names}} from ${JSON.stringify(load(`shared/${from.slice(2)}`))};`;
    const list = names.split(",").map((n) => n.trim()).filter(Boolean).map((n) => n.replace(/ as /, ": "));
    const used = from === "herdr" ? "globalThis.herdr" : `new Proxy({}, { get: () => globalThis.stub })`;
    return `const { ${list.join(", ")} } = ${used};`;
  });
  writeFileSync(file, `const View = class {};\n${source.replace(/^const \{ View, /m, "const { ")}`);
  return file;
}

const cx = { bind_keys: () => {}, stop_propagation: () => {}, spawn: (fn) => { fn(cx); }, notify: () => {}, sleep: () => later(() => null), focus_handle: () => chain(), timer: { after: () => {}, every: () => {} } };
const settle = async () => { for (let i = 0; i < 40; i++) await new Promise((done) => setImmediate(done)); };
const json = (p) => JSON.parse(app.files[p] ?? "null");
const GROUPS = "/app/dactyl/groups.json";
const SETTINGS = "/app/settings.json";
const session = [{ id: "s1", name: "web", machine: null, tabs: [{ id: "tb1", active: true }] }];

const { FromPointer, lift, menuMove } = await import(load("shared/dactyl-menus.js"));
const { Held } = await import(load("shared/dactyl-held.js"));
const { default: Menu } = await import(load("mods/dactyl-menu/main.js"));
const menu = (props, files = {}, more = {}) => {
  reset({ props, files, spaces: session, ...more });
  const view = new Menu();
  Object.assign(view, { at: 0, spot: new FromPointer(true), mode: "menu", keys: new Held(), groups: JSON.parse(files[GROUPS] ?? "{}").list ?? [], of: JSON.parse(files[GROUPS] ?? "{}").of ?? {}, handle: chain() });
  return view;
};
const pick = async (view, label) => {
  view.choose(view.items().findIndex((i) => i.label === label), cx);
  await settle();
};
const grouped = () => ({ [GROUPS]: JSON.stringify({ list: [{ id: "g1", name: "work" }, { id: "g2", name: "play" }], of: { s1: "g1" } }) });
const space = { kind: "space", target: { id: "s1" } };

await pick(menu(space, grouped()), "Move to play");
eq("moving to a group is saved", json(GROUPS)?.of, { s1: "g2" });
eq("and the menu closes afterwards", app.closed, true);
await pick(menu(space, grouped()), "Remove from group");
eq("removing from a group is saved", json(GROUPS)?.of, {});

let view = menu(space);
view.ask = function (_mode, _value, done) { this.done = done; this.text = "client work"; };
await pick(view, "Move to new group");
view.finish(cx);
await settle();
eq("a new group is saved", json(GROUPS)?.list.map((g) => g.name), ["client work"]);

const WT = (path, branch, more = "") => `worktree ${path}\nHEAD 1234567890\n${branch ? `branch refs/heads/${branch}` : "detached"}\n${more}\n`;
const TREES = WT("/w/shop", "main") + WT("/w/cart", "cart") + WT("/w/held", "held", "locked\n") + WT("/w/loose", null);
const sessionMenu = (cwd, { branch = null, active = false, git = { code: 0, stdout: TREES, stderr: "" } } = {}) => {
  const asked = [];
  const v = menu(space, {}, { spaces: [{ ...session[0], active }], panes: [{ pane: "p1", tab: "tb1", terminal: "t1", cwd, branch }], exec: (command, args) => { asked.push([command, ...args]); return args.includes("list") ? git : { code: 1, stdout: "", stderr: "" }; } });
  v.findWorktrees(cx);
  return Object.assign(v, { asked });
};
const labelsOf = (v) => v.items().map((i) => i.label);
const inside = async (cwd) => {
  const v = sessionMenu(cwd);
  await settle();
  await pick(v, "Worktrees...");
  return labelsOf(v);
};
view = sessionMenu("/tmp", { git: { code: 128, stdout: "", stderr: "fatal: not a git repository" } });
await settle();
eq("a session outside a repository has no worktree row", labelsOf(view).includes("Worktrees..."), false);
view = sessionMenu("/w/cart", { branch: "cart" });
eq("a known branch shows the row at once", labelsOf(view).slice(-2), ["Worktrees...", "Close session"]);
await settle();
view = sessionMenu("/w/loose");
view.at = view.items().length - 1;
eq("without one it waits for git", labelsOf(view).includes("Worktrees..."), false);
await settle();
eq("and then comes in without moving the choice", [labelsOf(view).at(-2), labelsOf(view)[view.at]], ["Worktrees...", "Close session"]);
eq("git is asked with the repository's own monitor off", view.asked.filter((a) => a.includes("git")).every((a) => a.includes("core.fsmonitor=false")), true);
eq("the worktree rows of a linked one", await inside("/w/cart/src"), ["Open worktree", "New worktree", "Rename worktree cart", "Delete worktree cart"]);
eq("the main and a locked one are not renamed or deleted", [await inside("/w/shop"), await inside("/w/held")], [["Open worktree", "New worktree"], ["Open worktree", "New worktree"]]);
eq("one without a branch is not renamed", await inside("/w/loose"), ["Open worktree", "New worktree", "Delete worktree detached at 1234567"]);
view = sessionMenu("/w/cart");
await settle();
await pick(view, "Worktrees...");
eq("the group stays open", app.closed, false);
await pick(view, "Delete worktree cart");
eq("delete only opens the list, for that session", [app.closed, app.ran, app.shared["dactyl.worktrees.start"]?.verb, app.shared["dactyl.worktrees.start"]?.space], [true, [["mod.open", { name: "dactyl-worktrees" }]], "delete", "s1"]);

view = sessionMenu("/w/cart");
await settle();
await pick(view, "Worktrees...");
globalThis.window = { mouse_position: () => ({ x: 180, y: 245 }) };
await pick(view, "Open worktree");
eq("a second click on the last row meets a guard under the pointer", [app.opened?.props.kind, app.opened?.at, app.ran.length], ["guard", { x: 168, y: 233 }, 1]);
app.opened = null;
view.choose(0, cx, "enter");
eq("the keyboard needs none", app.opened, null);
delete globalThis.window;

view = sessionMenu("/w/cart", { active: true });
await settle();
await pick(view, "Worktrees...");
eq("the shown session's own worktree has no delete", labelsOf(view), ["Open worktree", "New worktree", "Rename worktree cart"]);
view = sessionMenu("/w/cart");
app.panes = [...app.panes, { pane: "p2", tab: "tb1", terminal: "t2", cwd: "/w/loose" }];
await settle();
await pick(view, "Worktrees...");
eq("a session in two worktrees renames and deletes neither", labelsOf(view), ["Open worktree", "New worktree"]);
view = sessionMenu("/w/cart", { branch: "cart" });
view.choose(view.items().findIndex((i) => i.label === "Worktrees..."), cx);
eq("the rows wait for git", labelsOf(view).includes("Worktrees..."), true);
await settle();
eq("and open whole", labelsOf(view).length, 4);
view = sessionMenu("/w/cart", { branch: "cart" });
const timers = [];
view.choose(view.items().findIndex((i) => i.label === "Worktrees..."), { ...cx, timer: { after: (_ms, fn) => timers.push(fn) } });
timers.forEach((fn) => fn(cx));
const early = labelsOf(view);
await settle();
eq("or without it, and then stay as they are", [early, labelsOf(view)], [["Open worktree", "New worktree"], ["Open worktree", "New worktree"]]);
view = sessionMenu("/w/cart", { branch: "cart" });
const again = () => view.choose(view.items().findIndex((i) => i.label === "Worktrees..."), { ...cx, timer: { after() {} } });
again();
again();
eq("a second click goes on waiting", [labelsOf(view).includes("Worktrees..."), app.closed], [true, false]);
await settle();
eq("and the rows are whole then", labelsOf(view).length, 4);
view = sessionMenu("/w/cart");
await settle();
Object.assign(view, { appear: { on: (el) => el }, at: labelsOf(view).indexOf("Worktrees...") });
view.render(cx);
app.keyed({ key: "enter" }, cx);
view.render(cx);
app.keyed({ key: "enter", is_held: true }, cx);
app.keyed({ key: "enter" }, cx);
eq("a held enter opens the rows and takes none", [labelsOf(view).length, app.closed], [4, false]);

const { default: Confirm } = await import(load("mods/dactyl-confirm/main.js"));
view = menu(space, {}, { spaces: [{ ...session[0], named: false }] });
await pick(view, "Rename session");
const renaming = app.shared["dactyl.confirm"];
eq("rename opens our own dialog with the name in it", [app.ran, renaming?.title, renaming?.value, renaming?.command, renaming?.args], [[["mod.open", { name: "dactyl-confirm" }]], "Rename session", "web", "space.rename", { id: "s1" }]);
const saved = (typed) => {
  app.ran = [];
  Object.assign(new Confirm(), { ask: renaming, input: { value: () => typed } }).accept();
  return app.ran;
};
eq("a new name is sent", saved(" api "), [["space.rename", { id: "s1", name: "api" }]]);
eq("an empty one goes back to the automatic name", saved(""), [["space.rename", { id: "s1", name: "" }]]);
eq("an unchanged one is not sent", saved("web"), []);

view = menu({ kind: "group", target: { id: "g1" } }, grouped());
view.ask = function (_mode, _value, done) { this.done = done; this.text = "office"; };
await pick(view, "Rename group");
view.finish(cx);
await settle();
eq("renaming a group is saved", json(GROUPS)?.list[0].name, "office");

view = menu({ kind: "group", target: { id: "g1" } }, grouped());
view.choose(view.items().findIndex((i) => i.label === "Delete group"), cx);
view.appear = { on: (el) => el };
view.render(cx);
app.keyed({ key: "enter" }, cx);
await settle();
eq("deleting a group is saved, with its sessions moved out", [json(GROUPS)?.list.map((g) => g.id), json(GROUPS)?.of], [["g2"], {}]);

await pick(menu({ kind: "theme", target: {} }), "Dactyl Light");
eq("picking a theme saves its appearance", json(SETTINGS)?.appearance, "light");
await pick(menu({ kind: "theme", target: {} }, { [SETTINGS]: '{"appearance":"light","zoom":1}' }), "Match system");
eq("match system is saved", json(SETTINGS), { zoom: 1 });

await pick(menu(space, grouped(), { refuse: true }), "Move to play");
eq("a failed write says so", app.notices.map((n) => n.title), ["Not saved"]);

const { askClose, asksForWindow, closePlan, runningName } = await import(load("shared/dactyl-close.js"));
const { endedText, endedWith } = await import(load("shared/dactyl-bar.js"));
const term = (address, argv, extra = {}) => ({ address, state: "live", program: { key: "program", name: argv[0] }, foreground: { name: argv[0].split("/").pop(), argv }, ...extra });
const shell = { key: "shell", name: "bash", shell: true };
eq("a shell at its prompt is idle", runningName(term("t1", ["/bin/bash"], { program: shell })), null);
eq("a login shell is idle", runningName(term("t1", ["-zsh"], { program: shell })), null);
eq("a shell with a start file is idle", runningName(term("t1", ["bash", "--rcfile", "/x", "-i"], { program: shell })), null);
const kept = (label, pid = 7) => term("t1", ["sh", "-c", "..."], { pid, labels: { "rex.ended": label } });
eq("a program that ended in a kept terminal is not running", [runningName(kept("4 7")), runningName(kept("4 6"))], [null, "sh -c ..."]);
eq("and its pane says how it ended", ["0 7", "4 7"].map((label) => endedText(endedWith(kept(label)))), ["Finished", "Exited 4"]);
eq("a shell running a script is not", runningName(term("t1", ["bash", "build.sh"], { program: shell })), "bash build.sh");
eq("nor one running a command string", runningName(term("t1", ["sh", "-lc", "make"], { program: shell })), "sh -lc make");
eq("a command is named with its arguments", runningName(term("t1", ["sleep", "600"])), "sleep 600");
eq("an agent is named", runningName(term("t1", ["node", "cli.js"], { program: { key: "claude", name: "Claude Code", agent: true } })), "Claude Code");
eq("a finished terminal is idle", runningName(term("t1", ["sleep", "1"], { state: "finished" })), null);

const model = (terms, tabs = [["p1"]]) => ({
  spaces: [{ id: "s1", active: true, tabs: tabs.map((_p, i) => ({ id: `tb${i + 1}`, active: i === 0 })) }],
  panes: tabs.flatMap((ids, i) => ids.map((pane) => ({ pane, tab: `tb${i + 1}`, terminal: pane.replace("p", "t") }))),
  terminals: terms,
  focused: null,
});
const busy = term("t1", ["sleep", "600"]);
let plan = closePlan("pane.close", { pane: "p1" }, model([busy]));
eq("a session's last pane closes as the session, confirmed", [plan.command, plan.args], ["space.close", { id: "s1", confirmed: true }]);
eq("and names what runs", plan.names, ["sleep 600"]);
plan = closePlan("pane.close", { pane: "p1" }, model([busy], [["p1", "p2"]]));
eq("one of two panes closes alone", [plan.command, plan.args], ["pane.close", { pane: "p1" }]);
plan = closePlan("tab.close", { id: "tb2" }, model([busy, term("t2", ["vim"])], [["p1"], ["p2"]]));
eq("a tab names only its own programs", [plan.command, plan.names], ["tab.close", ["vim"]]);
plan = closePlan("space.close", {}, model([busy, term("t9", ["cargo", "test"], { parent: "t1" })]));
eq("hidden children end too, so they are named", plan.names, ["sleep 600", "cargo test"]);

const idle = term("t1", ["/bin/bash"], { program: shell });
const close = (command, options, terms, tabs = [["p1", "p2"]]) => {
  const m = model(terms, tabs);
  reset({ options, spaces: m.spaces, panes: m.panes, terminals: m.terminals });
  const asked = askClose(command, command === "pane.close" ? { pane: "p1" } : {});
  return [asked, app.ran.map((r) => r[0]), app.shared["dactyl.confirm"]?.body ?? null];
};
eq("by default an idle pane just closes", close("pane.close", {}, [idle]), [false, ["pane.close"], null]);
eq("by default a busy one asks", close("pane.close", {}, [busy]), [true, ["mod.open"], "sleep 600 is still running. Closing ends it."]);
eq("never asking closes a busy one", close("pane.close", { ask_close: "never" }, [busy]), [false, ["pane.close"], null]);
eq("always asking stops an idle one", close("pane.close", { ask_close: "always" }, [idle]), [true, ["mod.open"], "Closing ends its terminal."]);
eq("always, on a session's last pane, closes the session confirmed", [close("pane.close", { ask_close: "always" }, [idle], [["p1"]])[0], app.shared["dactyl.confirm"].command], [true, "space.close"]);
eq("never, on a session, confirms it itself", [close("space.close", { ask_close: "never" }, [busy]), app.ran[0][1]], [[false, ["space.close"], null], { id: "s1", confirmed: true }]);

eq("by default the window button closes at once", close("window.close", {}, [busy]), [false, ["window.close"], null]);
eq("asking when busy names what keeps running", close("window.close", { ask_window: "running" }, [busy]), [true, ["mod.open"], "sleep 600 keeps running after the window closes."]);
eq("and lets an idle window close", close("window.close", { ask_window: "running" }, [idle]), [false, ["window.close"], null]);
eq("always asks about an idle window", close("window.close", { ask_window: "always" }, [idle])[2], "Closing the window quits Dactyl. Terminals keep running.");
eq("only the shortcut asks by default", ["never", "shortcut", "running", "always"].map((w) => [asksForWindow(w, [], true), asksForWindow(w, [], false)]),
  [[false, false], [true, false], [false, false], [true, true]]);

const block = { flavor: "a.b.clock", title: "Clock", about: "", plugin: "clock", reason: null, options: {}, needs: [], fields: [] };
const beside = { kind: undefined, tab: "pane", target: { pane: "p1", terminal: "t1" } };
const withBlocks = (list) => {
  const view = menu(beside, {}, { panes: [{ pane: "p1", tab: "tb1", terminal: "t1", focused: true }], shared: { "dactyl.blocks": list } });
  app.ran = [];
  return view;
};
eq("no blocks, nothing about them in the menu", withBlocks([]).items().some((i) => i.head === "Blocks"), false);
eq("blocks are listed in the pane's menu", withBlocks([block]).items().filter((i) => i.head === "Blocks").map((i) => i.label), ["Clock"]);
const { default: PaneMenu } = await import(load("mods/dactyl-pane-menu/main.js"));
for (const [name, open] of [["terminal", () => menu(beside, {}, { panes: [{ pane: "p1", tab: "tb1", terminal: "t1", focused: true }] })],
  ["pane", () => { reset({ props: { pane: "p1" } }); return Object.assign(new PaneMenu(), { at: 0 }); }]]) {
  view = open();
  eq(`with the tab bar shown the ${name} menu has no row for it`, view.items().some((i) => i.label === "Show the tab bar"), false);
  app.options = { bar_hidden: true };
  const row = view.items().find((i) => i.label === "Show the tab bar");
  view.choose(name === "pane" ? row : view.items().findIndex((i) => i.label === row.label), cx);
  await settle();
  eq(`with it hidden the ${name} menu brings it back`, [json(SETTINGS)?.layouts?.dactyl?.bar_hidden, app.closed], [false, true]);
}
const paneOf = (argv) => {
  const view = withBlocks([block]);
  app.terminals = [{ address: "t1", pid: 5, argv }];
  return view;
};
eq("a shell's menu has no devtools", paneOf(["zsh"]).items().some((i) => i.label === "Toggle devtools"), false);
await pick(paneOf(["/x/dactyl-browser", "http://localhost:3000"]), "Toggle devtools");
eq("a browser pane's menu opens or closes them for that pane", [app.closed, app.ran], [true, [["dactyl-topbar.page_devtools:p1", undefined]]]);
const calls = [];
const opening = (list, answer = { argv: ["run", "clock"] }) => {
  const view = withBlocks(list);
  app.exec = (_command, args) => { calls.push([...args]); return { code: 0, stdout: JSON.stringify(answer), stderr: "" }; };
  return view;
};
await pick(opening([block]), "Clock");
eq("choosing one reads its program", calls.at(-1)?.slice(-4), ["block", "new", "a.b.clock", "--print"]);
eq("and the window splits beside that pane with it", app.ran, [["pane.split", { direction: "right", pane: "p1", argv: ["run", "clock"] }]]);
eq("and the menu closes afterwards, with no notice", [app.closed, app.notices], [true, []]);
calls.length = 0;
await pick(opening([{ ...block, reason: "plugin_disabled" }]), "Clock");
eq("an unavailable one says why and starts nothing", [calls.length, app.notices.map((n) => n.title)], [0, ["Clock is unavailable"]]);
calls.length = 0;
await pick(opening([{ ...block, reason: "plugin_failed" }]), "Restart Clock");
eq("a stopped one is restarted", calls.find((c) => c.includes("api"))?.slice(-3), ["call", "server.plugin_restart", '{"name":"clock"}']);
eq("and says so", app.notices.map((n) => n.title), ["Clock restarted"]);
calls.length = 0;
await pick(opening([{ ...block, needs: ["city"] }]), "Clock");
eq("one that needs options opens the form", [calls.length, app.ran, app.shared["dactyl.blocks.form"]?.pane], [0, [["mod.open", { name: "dactyl-block-form" }]], "p1"]);

view = opening([block]);
view.options(view.items().find((i) => i.label === "Clock"));
eq("any block's options can be asked for", [app.closed, app.ran.at(-1)?.[1].name, app.shared["dactyl.blocks.form"]?.flavor], [true, "dactyl-block-form", "a.b.clock"]);

view = opening([{ ...block, settings: [{ name: "city" }] }]);
view.options(view.items().find((i) => i.label === "Clock"));
eq("one with settings of its own opens them", [app.opened?.mod, app.opened?.props], ["dactyl-settings", { section: "blocks", block: "a.b.clock" }]);

const tabMenu = (list) => {
  const v = menu({ kind: "tab", target: { id: "tb1", space: "s1" } }, {}, { shared: { "dactyl.blocks": list } });
  app.ran = [];
  app.exec = () => ({ code: 0, stdout: '{"argv":["run"]}', stderr: "" });
  return v;
};
const openMenu = (target) => {
  const v = menu({ kind: "open", target }, {}, { panes: [{ pane: "p1", tab: "tb1", terminal: "t1", focused: true }], shared: { "dactyl.blocks": [block] } });
  app.ran = [];
  app.exec = () => ({ code: 0, stdout: '{"argv":["run"]}', stderr: "" });
  return v;
};
eq("a right click on a split button offers a terminal and the blocks", openMenu({ place: "down", pane: "p1" }).items().map((i) => [i.label, i.head ?? ""]), [["Terminal", ""], ["Clock", "Blocks"]]);
await pick(openMenu({ place: "down", pane: "p1" }), "Clock");
eq("and the block opens on that side of the pane", app.ran, [["pane.split", { direction: "down", pane: "p1", argv: ["run"] }]]);
await pick(openMenu({ place: "down", pane: "p1" }), "Terminal");
eq("and a terminal does too", app.ran, [["pane.split", { direction: "down", pane: "p1" }]]);
await pick(openMenu({ place: "tab", space: "s1" }), "Clock");
eq("from the new tab button the block opens as a tab", app.ran, [["tab.new", { space: "s1", argv: ["run"] }]]);

eq("the tab menu lists blocks for a new tab", tabMenu([block]).items().filter((i) => i.head === "New tab with").map((i) => i.label), ["Clock"]);
await pick(tabMenu([block]), "Clock");
eq("and opens one as a tab", app.ran, [["tab.new", { space: "s1", argv: ["run"] }]]);

view = withBlocks([]);
app.shared["dactyl.blocks.problem"] = { file: "init.lua", path: "/h/init.lua", line: "init.lua:2: oops" };
await pick(view, "init.lua has an error");
eq("a broken init.lua opens from the menu", app.ran.map((r) => [r[0], r[1].argv?.at(-1)]), [["terminal.open", "/h/init.lua"]]);
const plus = (more = {}) => openMenu({ place: "session", ...more });
const rows = (v) => v.items().map((i) => [i.label, i.head ?? ""]);
eq("the sidebar's + offers a terminal and the blocks", rows(plus()), [["Terminal", ""], ["Clock", "Blocks"]]);
await pick(plus(), "Terminal");
eq("its terminal is a new session on this computer", app.ran, [["space.new", { machine: "" }]]);
await pick(plus(), "Clock");
eq("and a block is a new session running it", app.ran, [["space.new", { machine: "", argv: ["run"] }]]);
view = plus();
app.exec = () => ({ code: 1, stdout: "", stderr: "rex: no clock here" });
await pick(view, "Clock");
eq("one that cannot open makes no session and says why", [app.ran, app.notices.map((n) => [n.title, n.body])], [[], [["Clock did not open", "no clock here"]]]);
eq("another machine's + offers a terminal only", rows(plus({ machine: "box" })), [["Terminal", ""]]);
await pick(plus({ machine: "box" }), "Terminal");
eq("and opens it there", app.ran, [["space.new", { machine: "box" }]]);
eq("a Rex server's + offers a terminal only", rows(plus({ rex: "0123abcd" })), [["Terminal", ""]]);
view = plus({ rex: "0123abcd" });
const asked = [];
app.exec = (_command, args) => { asked.push(args.slice(-2)); return { code: 0, stdout: "", stderr: "" }; };
await pick(view, "Terminal");
eq("and asks that server for a session", [asked, app.ran, app.closed], [[["new-session", "0123abcd"]], [], true]);
const many = [...Array(7)].map((_, i) => ({ ...block, flavor: `a.b.${i}`, title: `Block ${i}` }));
view = menu({ kind: "open", target: { place: "session" } }, {}, { shared: { "dactyl.blocks": many } });
await pick(view, "More blocks...");
eq("more blocks keeps asking for a new session", app.shared["dactyl.palette.start"]?.where, { place: "session" });
view = menu({ kind: "open", target: { place: "session" } }, {}, { shared: { "dactyl.blocks": [{ ...block, needs: ["city"] }] } });
await pick(view, "Clock");
eq("and so does a block that asks for options first", app.shared["dactyl.blocks.form"]?.place, "session");

const { below, placeAt } = await import(load("shared/dactyl-status.js"));
const button = { x: 600, y: 12, width: 40, height: 32 };
const at = (zoom, f) => { app.settings = { zoom }; return f(); };
eq("a menu opens under its button, 6 px lower, at every zoom", [0.5, 1, 1.5].map((z) => at(z, () => below(button, 200))), [{ x: 600, y: 47 }, { x: 600, y: 50 }, { x: 600, y: 53 }]);
eq("and its right edge meets the button's", [0.5, 1, 1.5].map((z) => at(z, () => below(button, 200, "right", 4)).x + 200 * z), [640, 640, 640]);
eq("one too wide for that stays in the window", at(1.5, () => below(button, 500, "right")).x, 8);
eq("a menu from the keyboard keeps clear of the bar", at(1.5, () => placeAt(60, 60)), { x: 90, y: 90 });
app.settings = {};

eq("a menu with room under the pointer stays there", lift(270, 600, 900), 0);
eq("one without ends at the pointer", [lift(270, 700, 900), lift(270, 892, 900)], [192, 0]);
eq("and never leaves the window", [lift(270, 150, 300), lift(400, 150, 300)], [14, 0]);
const pointer = { x: 50, y: 860 };
globalThis.window = { mouse_position: () => ({ ...pointer }), viewport_size: () => ({ width: 1400, height: 900 }) };
const mouse = new FromPointer();
eq("a menu from the mouse starts on no item, one from the keyboard on the first", [mouse.first, new FromPointer(true).first], [-1, 0]);
eq("a second click where the menu opened is no choice", mouse.still(), true);
pointer.y -= 30;
eq("one after the pointer moved is", mouse.still(), false);
mouse.turn();
eq("until the menu asks its next question there", mouse.still(), true);
const { now } = Date;
Date.now = () => now() + 600;
eq("a click there well after it opened is a choice", mouse.still(), false);
Date.now = now;
const startsAt = (props) => { reset({ props }); const view = new PaneMenu(); view.init({}, cx); return view.at; };
eq("a pane's menu starts on its first item from the keyboard, on none from its button", [startsAt({ overlay: "o1" }), startsAt({ overlay: "o1", pane: "p1" })], [0, -1]);
delete globalThis.window;

const labels = ["Rename pane", "Split right", "Split down", "Close pane"];
const press = (key, at, more = {}) => menuMove({ key, ...more }, labels, at);
eq("down and up from no item take the first and the last", [press("down", -1), press("up", -1)], [0, 3]);
eq("home and end take the ends", [press("home", 2), press("end", 0)], [0, 3]);
eq("a letter takes the next item it starts", [press("s", 0, { key_char: "s" }), press("s", 1, { key_char: "S" }), press("s", 2, { key_char: "s" })], [1, 2, 1]);
eq("and leaves a shortcut or a letter of no item alone", [press("s", 0, { key_char: "s", modifiers: { control: true } }), press("z", 0, { key_char: "z" }), press("enter", 0)], [null, null, null]);
rmSync(dir, { recursive: true, force: true });
finish();
