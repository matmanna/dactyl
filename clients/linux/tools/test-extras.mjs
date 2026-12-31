// run: node clients/linux/tools/test-extras.mjs
import { readFileSync } from "node:fs";
import { snapshot, diffClosed, remember, reopenSteps, describe, MAX_UNDO, withoutTerminals } from "../shared/dactyl-undo.js";
import { toggle, settle, markState } from "../shared/dactyl-unread.js";
import { parseProbe, fullscreenPlan, readyToUpdate, parseInfo, startedWith, questions } from "../shared/dactyl-system.js";
import { add, drop, patch, allPlan, onePlan, keepSteps, layoutFor, floatKey } from "../shared/dactyl-float.js";
import { parseWorktrees, parseBranches, validBranch, folderFor, settingBase, addArgs, worktreeAt, sessionsIn, titleOf, gitError, nameProblem, folderAfter } from "../shared/dactyl-worktrees.js";
import { normalizeChord, eventToken, parse, Leader, toRun } from "../mods/dactyl-leader/sequences.js";
import { rowText, screenText, candidates, resolve, selectedText, isBinary } from "../mods/dactyl-quicklook/scan.js";
import { strip, tail, errorsOf, sections } from "../mods/dactyl-diagnostics/report.js";
import { eq, fakeHost, finish } from "./harness.mjs";

// undo close
const pane = (id, tab, extra = {}) => ({ pane: id, terminal: `t-${id}`, tab, cwd: `/w/${id}`, name: null, program: { shell: true }, ...extra });
const tabOf = (id, extra = {}) => ({ id, name: id, named: false, ...extra });
const spaceOf = (id, tabs, extra = {}) => ({ id, name: id, named: false, folder: `/w/${id}`, machine: null, tabs, ...extra });
const ready = [{ name: null, layout: "ready" }];
const world = (spaces, panes, terms = []) => snapshot(spaces, panes, terms, ready);
const before = world([spaceOf("s1", [tabOf("a"), tabOf("b")]), spaceOf("s2", [tabOf("c")])], [pane("p1", "a"), pane("p2", "a"), pane("p3", "b"), pane("p4", "c")]);
const tabGone = world([spaceOf("s1", [tabOf("a")]), spaceOf("s2", [tabOf("c")])], [pane("p1", "a"), pane("p2", "a"), pane("p4", "c")]);
const closedTab = diffClosed(before, tabGone);
eq("closing a tab records one tab entry", closedTab.map((e) => [e.kind, e.space, e.panes.length]), [["tab", "s1", 1]]);
const paneGone = world([spaceOf("s1", [tabOf("a"), tabOf("b")]), spaceOf("s2", [tabOf("c")])], [pane("p1", "a"), pane("p3", "b"), pane("p4", "c")]);
eq("closing a pane records one pane entry", diffClosed(before, paneGone).map((e) => [e.kind, e.tab, e.panes[0].cwd]), [["pane", "a", "/w/p2"]]);
const spaceGone = world([spaceOf("s1", [tabOf("a"), tabOf("b")])], [pane("p1", "a"), pane("p2", "a"), pane("p3", "b")]);
const closedSpace = diffClosed(before, spaceGone);
eq("closing a session records the session, not its tabs", closedSpace.map((e) => [e.kind, e.tabs.length]), [["space", 1]]);
const moved = world([spaceOf("s1", [tabOf("a"), tabOf("b")]), spaceOf("s2", [tabOf("c")])], [pane("p1", "a"), pane("p3", "b"), pane("p2", "b"), pane("p4", "c")]);
eq("a pane dragged to another tab is not a close", diffClosed(before, moved), []);
eq("no spaces at all is not a close", diffClosed(before, world([], [])), []);
const offline = snapshot([spaceOf("s1", [tabOf("a")])], [pane("p1", "a")], [], [{ name: "m", layout: "unavailable" }]);
eq("an unavailable machine records nothing", diffClosed(before, offline), []);
eq("first snapshot records nothing", diffClosed(null, before), []);
const mods = world([spaceOf("s1", [tabOf("a")])], [{ pane: "m1", terminal: null, mod: "files", tab: "a" }]);
eq("a mod pane is not recorded", diffClosed(mods, world([spaceOf("s1", [])], [])), []);
eq("history keeps the last 20", remember(Array.from({ length: 19 }, (_, i) => ({ i })), [{ i: 19 }, { i: 20 }], 5).length, MAX_UNDO);
const cur = (spaces, tabs, live = []) => ({ spaces: new Set(spaces), tabs: new Set(tabs), live: new Set(live) });
eq("reopen a tab in its session", reopenSteps(closedTab[0], cur(["s1"], ["a", "c"])), [["tab.new", { space: "s1", folder: "/w/p3" }]]);
eq("reopen a tab whose session is gone", reopenSteps(closedTab[0], cur([], [])), [["tab.new", { folder: "/w/p3" }]]);
eq("reopen a tab from a live terminal", reopenSteps(closedTab[0], cur(["s1"], [], ["t-p3"])), [["terminal.keep", { terminal: "t-p3", place: "tab" }]]);
eq("reopen a pane beside its tab", reopenSteps(diffClosed(before, paneGone)[0], cur(["s1"], ["a"])), [["tab.select", { id: "a" }], ["terminal.open", { folder: "/w/p2", place: "right" }]]);
eq("reopen a pane whose tab is gone as a tab", reopenSteps(diffClosed(before, paneGone)[0], cur(["s1"], [])), [["tab.new", { space: "s1", folder: "/w/p2" }]]);
const agent = world([spaceOf("s1", [tabOf("a", { name: "work", named: true })])], [pane("p1", "a", { program: { shell: false } }), pane("p2", "a")], [{ address: "t-p1", argv: ["claude"] }]);
const agentGone = diffClosed(agent, world([spaceOf("s1", [])], []));
eq("a tab reopens with its name, agent and extra panes", reopenSteps(agentGone[0], cur(["s1"], [])), [["tab.new", { space: "s1", name: "work", folder: "/w/p1", argv: ["claude"] }], ["terminal.open", { folder: "/w/p2", place: "right" }]]);
eq("reopen a session with two tabs", reopenSteps({ kind: "space", name: "x", folder: "/w", machine: "m", tabs: [{ name: null, panes: [{ cwd: "/w/a", shell: true }] }, { name: "t", panes: [{ cwd: "/w/b", shell: true }] }] }, cur([], [])),
  [["space.new", { name: "x", folder: "/w", machine: "m", folder: "/w/a" }], ["tab.new", { name: "t", folder: "/w/b" }]]);
eq("nothing to undo", reopenSteps(null, cur([], [])), []);
eq("entry is described by its folder", describe(closedTab[0]), "p3");

// mark as unread
let flags = toggle({}, "a");
eq("mark sets a flag", Object.keys(flags), ["a"]);
eq("mark again clears it", toggle(flags, "a"), {});
const view = (activeSpace, activeTab) => [{ id: "s1", active: activeSpace, tabs: [{ id: "a", active: activeTab === "a" }, { id: "b", active: activeTab === "b" }] }];
eq("a flag on the shown tab stays until it was left", settle(flags, view(true, "a")) === flags, true);
flags = settle(flags, view(true, "b"));
eq("leaving the tab arms the flag", flags, { a: { armed: true } });
eq("an unchanged map is returned as it was", settle(flags, view(true, "b")) === flags, true);
eq("showing the tab clears the flag", settle(flags, view(true, "a")), {});
eq("another session being shown does not clear it", settle(flags, view(false, "a")), flags);
eq("a closed tab drops its flag", settle(flags, []), {});
eq("unread shows as finished on an idle tab", markState("idle", true), "done");
eq("unread shows as finished on a tab with no status", markState(null, true), "done");
eq("working stays working", markState("working", true), "working");
eq("blocked stays blocked", markState("blocked", true), "blocked");
eq("no flag changes nothing", markState("idle", false), "idle");

// full screen and update
eq("probe parse", parseProbe("niri=1 hypr= sway= wmctrl=/usr/bin/wmctrl"), { niri: true, hypr: false, sway: false, wmctrl: true });
eq("niri first", fullscreenPlan({ niri: true, hypr: true, wmctrl: true }), { cmd: "niri", args: ["msg", "action", "fullscreen-window"] });
eq("hyprland", fullscreenPlan({ hypr: true, wmctrl: true }), { cmd: "hyprctl", args: ["dispatch", "fullscreen"] });
eq("sway", fullscreenPlan({ sway: true }), { cmd: "swaymsg", args: ["fullscreen", "toggle"] });
eq("wmctrl as the fallback", fullscreenPlan({ wmctrl: true }), { cmd: "wmctrl", args: ["-r", ":ACTIVE:", "-b", "toggle,fullscreen"] });
eq("nothing available", fullscreenPlan({}), null);
eq("garbled probe finds nothing", fullscreenPlan(parseProbe("")), null);
eq("idle when nothing works", readyToUpdate([{ status: "idle" }, { status: "done" }, { status: "blocked" }]), true);
eq("not idle while one works", readyToUpdate([{ status: "idle" }, { status: "working" }]), false);

eq("a source checkout has no release info", parseInfo('{"kind":"source","available":false}'), null);
eq("updater output that is not json is ignored", parseInfo("dactyl: boom"), null);
eq("release info is read", parseInfo('{"kind":"release","installed":"0.1.0"}').installed, "0.1.0");
eq("a new window records the version it started with", startedWith({ pid: 1, started: "0.1.0", told: "0.2.0" }, 2, "0.2.0"), { state: { pid: 2, started: "0.2.0", told: "0.2.0" }, changed: false });
eq("the same window sees a version installed under it", startedWith({ pid: 1, started: "0.1.0" }, 1, "0.2.0").changed, true);
eq("and says so once", startedWith({ pid: 1, started: "0.1.0", finished: "0.2.0" }, 1, "0.2.0").changed, false);

// floating panes
let fl = add([], "t7");
eq("float adds an entry", fl, [{ terminal: "t7", key: "float-t7", minimized: false, overlay: null }]);
eq("float twice keeps one", add(fl, "t7").length, 1);
eq("minimize the focused float", onePlan(fl, "t7"), { minimize: ["t7"], restore: [] });
fl = patch(fl, "t7", { minimized: true });
eq("with none focused the hidden one returns", onePlan(fl, null), { minimize: [], restore: ["t7"] });
fl = add(fl, "t9");
eq("one shown float: minimize all hides it", allPlan(fl), { minimize: ["t9"], restore: [] });
eq("all hidden: minimize all restores", allPlan(fl.map((f) => ({ ...f, minimized: true }))), { minimize: [], restore: ["t7", "t9"] });
eq("dock removes the entry", drop(fl, "t7").map((f) => f.terminal), ["t9"]);
eq("window layout is a title bar over the terminal", layoutFor("t7").children.map((c) => c.content), [{ mod: "dactyl-float", props: { terminal: "t7" } }, { terminal: "t7" }]);
eq("window key", floatKey("t7"), "float-t7");
eq("dock goes beside the focused pane", keepSteps("t7", 1), [["terminal.keep", { terminal: "t7", place: "right" }]]);
eq("dock with no session left makes one", keepSteps("t7", 0), [["space.new", {}], ["terminal.keep", { terminal: "t7", place: "tab" }]]);
const closed = (...terminals) => terminals.map((terminal) => ({ terminal }));
eq("a floated pane is not a close", withoutTerminals([{ kind: "pane", panes: closed("t7") }], new Set(["t7"])), []);
eq("the rest of a closed tab stays", withoutTerminals([{ kind: "tab", panes: closed("t7", "t8") }], new Set(["t7"]))[0].panes, closed("t8"));
eq("a session emptied by floating is not a close", withoutTerminals([{ kind: "space", tabs: [{ panes: closed("t7") }] }], new Set(["t7"])), []);

// worktrees
const trees = parseWorktrees(`worktree /w/shop
HEAD 1111111aaaa
branch refs/heads/main

worktree /w/shop/.trees/fix a
HEAD 2222222bbbb
branch refs/heads/fix/a
locked in use

worktree /w/old
HEAD 3333333cccc
detached
prunable gitdir file points to non-existent location
`);
eq("worktree paths", trees.map((w) => w.path), ["/w/shop", "/w/shop/.trees/fix a", "/w/old"]);
eq("worktree branches", trees.map(titleOf), ["main", "fix/a", "detached at 3333333"]);
eq("worktree flags", trees.map((w) => [w.main, w.locked, w.missing]), [[true, false, false], [false, true, false], [false, false, true]]);
eq("remote branches without a local one", parseBranches("refs/heads/main\nrefs/remotes/origin/HEAD\nrefs/remotes/origin/main\nrefs/remotes/origin/feat/x\nrefs/remotes/fork/feat/x\n"), [{ name: "main", from: null }, { name: "feat/x", from: "origin/feat/x" }]);
eq("branch names git takes", ["fix", "feat/x-1", "a.b"].filter(validBranch).length, 3);
eq("branch names git refuses", ["", "-d", "a b", "a..b", "/a", "a/", "a//b", ".a", "a/.b", "a.lock", "a~1", "a:b", "@", "HEAD", "a@{1}", "a."].filter(validBranch), []);
eq("worktree folder beside the repository", folderFor("/w/shop", "feat/x"), "/w/shop.worktrees/feat-x");
eq("worktree folder of a bare repository", folderFor("/w/shop.git", "x"), "/w/shop.worktrees/x");
eq("worktree folder from git config", [folderFor("/w/shop", "x", "/trees/"), folderFor("/w/shop", "x", ".trees")], ["/trees/shop/x", "/w/shop/.trees/shop/x"]);
eq("worktree folder from settings", ["~/trees", "/t", "trees", 5].map((d) => settingBase(JSON.stringify({ worktrees: { directory: d } }), "/home/x")).concat(settingBase("no", "/home/x")), ["/home/x/trees", "/t", "", "", ""]);
eq("add a new branch", addArgs({ name: "x", fresh: true }, "/p"), ["worktree", "add", "-b", "x", "--", "/p"]);
eq("add a remote branch", addArgs({ name: "x", from: "origin/x" }, "/p"), ["worktree", "add", "--track", "-b", "x", "--", "/p", "origin/x"]);
eq("a nested worktree is not its parent", worktreeAt(trees, "/w/shop/.trees/fix a/src").branch, "fix/a");
eq("a folder with the same start is not inside", worktreeAt(trees, "/w/shopping"), null);
const inTrees = [{ id: "s1", folder: "/w/shop/.trees/fix a" }, { id: "s2", folder: "/w/shop", machine: "box" }, { id: "s3", folder: "/w/shop/src" }];
eq("the sessions of a worktree", [["/w/shop", null], ["/w/shop", "box"], ["/w/old", null]].map(([p, m]) => sessionsIn(trees, p, inTrees, m).map((s) => s.id)), [["s3"], ["s2"], []]);
const wandered = [{ id: "s4", folder: "/w/old", tabs: [{ id: "t1" }, { id: "t2" }] }];
eq("a session is where its panes are now", ["/w/shop", "/w/old"].map((p) => sessionsIn(trees, p, wandered, null, [{ tab: "t1", cwd: "/elsewhere" }, { tab: "t2", cwd: "/w/shop/src" }]).length), [1, 0]);
eq("or where it started, when they are in no worktree", sessionsIn(trees, "/w/old", wandered, null, [{ tab: "t1", cwd: "/elsewhere" }]).length, 1);
eq("a folder named after its branch is renamed with it", folderAfter("/w/shop.worktrees/feat-x", "feat/x", "fix/y"), "/w/shop.worktrees/fix-y");
eq("any other folder stays", folderAfter("/w/mine", "feat/x", "fix/y"), "/w/mine");
eq("names that cannot be used", [["a..b", []], ["x", ["x"]], ["x/y", ["x"]], ["x", ["x/y"]]].map(([n, b]) => nameProblem(n, b)),
  ["Git does not take that as a branch name", "There is already a branch called x", "The branch x is in the way of that name", "The branch x/y is in the way of that name"]);
eq("a name below its own old one can be", nameProblem("x/y", ["x"], "x"), "");
eq("git's refusals in plain words", ["fatal: '/p' contains modified or untracked files, use --force to delete it", "fatal: working trees containing submodules cannot be moved or removed", "fatal: cannot move a locked working tree;"].map((stderr) => gitError({ stderr })),
  ["It has changes that are not committed", "It has submodules, and git cannot move or delete a worktree with those", "This worktree is locked"]);
eq("git's reason", gitError({ stderr: "Preparing worktree\nfatal: '/p' already exists\n" }), "'/p' already exists");

// key sequences and modes
eq("rex chord", normalizeChord("ctrl+b"), "ctrl-b");
eq("keys.json chord", normalizeChord("ctrl-b"), "ctrl-b");
eq("modifier order", normalizeChord("shift+ctrl+alt+x"), "ctrl-alt-shift-x");
eq("plain key", normalizeChord("c"), "c");
eq("shifted letter", normalizeChord("shift+c"), "C");
eq("shifted digit", normalizeChord("shift+1"), "!");
eq("space", normalizeChord("space"), " ");
eq("esc alias", normalizeChord("esc"), "escape");
eq("cmd alias", normalizeChord("cmd+k"), "super-k");
eq("bad chord", normalizeChord("hyper+k"), null);
eq("event: control chord", eventToken({ key: "b", modifiers: { control: true } }), "ctrl-b");
eq("event: plain character", eventToken({ key: "c", key_char: "c", modifiers: {} }), "c");
eq("event: shifted letter", eventToken({ key: "c", key_char: "C", modifiers: { shift: true } }), "C");
eq("event: quote", eventToken({ key: "'", key_char: '"', modifiers: { shift: true } }), '"');
const file = {
  sequences: { "ctrl+b>c": "tab.new", "ctrl+b>%": "pane.split:right", "ctrl+b>shift+5": "pane.split:right", "ctrl+b>r": "mode:resize", "ctrl+b>g>g": { command: "terminal.scroll", args: { to: "top" } } },
  modes: { resize: { h: "pane.resize:left", l: "pane.resize:right" } },
};
const parsed = parse(file);
eq("file parses without errors", parsed.errors, []);
let lead = new Leader(parsed, "ctrl-b");
eq("after the prefix the options show", lead.options().sort(), ["%", "c", "g", "r"]);
eq("one more key runs the command", lead.feed("c"), { done: true, run: "tab.new" });
lead = new Leader(parsed, "ctrl-b");
eq("a longer sequence waits", lead.feed("g"), { done: false });
eq("and then runs", lead.feed("g"), { done: true, run: { command: "terminal.scroll", args: { to: "top" } } });
lead = new Leader(parsed, "ctrl-b");
eq("an unmapped key cancels", lead.feed("z"), { done: true });
lead = new Leader(parsed, "ctrl-b");
eq("escape cancels", lead.feed("escape"), { done: true });
eq("an unknown prefix cancels at once", new Leader(parsed, "ctrl-x").feed("c"), { done: true });
lead = new Leader(parsed, "ctrl-b");
eq("a mode action enters the mode", lead.feed("r"), { done: false });
eq("a mode key runs and stays", lead.feed("h"), { done: false, run: "pane.resize:left" });
eq("a stray key in a mode stays", lead.feed("z"), { done: false });
eq("escape leaves the mode", lead.feed("escape"), { done: true });
const bare = new Leader(parse({ sequences: { "ctrl+b>c": "tab.new" } }));
eq("with no prefix the whole sequence is typed", [bare.feed("ctrl-b"), bare.feed("c")], [{ done: false }, { done: true, run: "tab.new" }]);
eq("empty file has no sequences", parse(null).tree.next, undefined);
eq("a sequence that is a prefix of another is reported", parse({ sequences: { "ctrl+b>c": "a", "ctrl+b>c>d": "b" } }).errors.length, 1);
eq("a missing mode is reported", parse({ sequences: { "ctrl+b>m": "mode:none" } }).errors, ["no mode named none"]);
eq("a bad chord is reported", parse({ sequences: { "hyper+b>c": "a" } }).errors, ["bad sequence: hyper+b>c"]);
const cmds = [{ name: "pane.split", args: [{ name: "direction" }] }, { name: "tab.select", args: [{ name: "index" }] }];
eq("name:value fills the first argument", toRun("pane.split:right", cmds), ["pane.split", { direction: "right" }]);
eq("numbers are numbers", toRun("tab.select:3", cmds), ["tab.select", { index: 3 }]);
eq("a bare command", toRun("tab.new", cmds), ["tab.new", {}]);
eq("an object action", toRun({ command: "layout.resize", args: { px: 240 } }, cmds), ["layout.resize", { px: 240 }]);
eq("a mod command", toRun("dactyl-topbar.go", cmds), ["dactyl-topbar.go", {}]);
eq("garbage action", toRun(5, cmds), null);

// quick look
const cell = (text) => ({ text, wide: false });
const row = (s, wrapped = false) => ({ cells: [...s].map((c) => cell(c === " " ? "" : c)), wrapped });
eq("row text", rowText(row("ab c  ")), "ab c");
eq("wrapped rows join", screenText([row("see /home/u/very/lo", true), row("ng/path.txt"), row("next")]), ["see /home/u/very/long/path.txt", "next"]);
const found = candidates(["error in src/main.rs:12:3, see https://example.com/docs.", "open ~/notes.md and ./run.sh (README.md)", "https://example.com/docs"]);
eq("finds links and paths", found.map((c) => c.value), ["https://example.com/docs", "src/main.rs", "~/notes.md", "./run.sh", "README.md"]);
eq("a link is not also a path", found.filter((c) => c.kind === "path").some((c) => c.value.includes("example")), false);
eq("relative path", resolve("src/main.rs", "/w/app/", "/home/u"), "/w/app/src/main.rs");
eq("dot path", resolve("./run.sh", "/w/app", "/home/u"), "/w/app/run.sh");
eq("home path", resolve("~/a", "/w", "/home/u"), "/home/u/a");
eq("absolute path", resolve("/etc/hosts", "/w", "/home/u"), "/etc/hosts");
const rows = new Map([[3, row("see notes.md now")]]);
eq("selection to text", selectedText(rows, { start: { row: 3, col: 4 }, end: { row: 3, col: 11 } }), "notes.md");
eq("selection backwards", selectedText(rows, { start: { row: 3, col: 11 }, end: { row: 3, col: 4 } }), "notes.md");
eq("no selection", selectedText(rows, null), "");
eq("binary detection", [isBinary("abc\u0000d"), isBinary("plain text")], [true, false]);

// diagnostics
eq("ansi stripped", strip("\u001b[2m2026\u001b[0m WARN"), "2026 WARN");
eq("tail keeps the last lines", [tail("a\n\nb\nc\n", 2), tail("a\r\n\r\nb\r\nc\r\n", 2)], [["b", "c"], ["b", "c"]]);
for (const [os, home] of [["linux", "/home/u"], ["macos", "/Users/u"]]) {
  eq(`what diagnostics runs on ${os}`, questions(home, "/home/u/app"),
    { status: ["env", ["HERDR_APP_HOME=/home/u/app", "herdr-app", "status"]], version: ["herdr-app", ["--version"]], log: ["tail", ["-n", "200", "/home/u/app/app.log"]] });
}
const asked = questions("C:\\Users\\O'Neil", "C:\\Users\\O'Neil\\.herdr-app-dactyl");
eq("on windows the window app is started by its path", [asked.status, asked.version].map(([program, args]) => [program, args.at(-1)]),
  ["status", "--version"].map((what) => ["powershell", `& ($env:LOCALAPPDATA + '\\Programs\\dactyl\\app\\herdr-app.exe') ${what}`]));
eq("on windows the log's end is read by powershell", [asked.log[0], asked.log[1].at(-1).split("; ")[1]],
  ["powershell", "Get-Content -Tail 200 -Encoding UTF8 -LiteralPath 'C:\\Users\\O''Neil\\.herdr-app-dactyl/app.log'"]);
eq("errors from status", errorsOf('{"errors": ["x", {"y": 1}]}'), ["x", '{"y":1}']);
eq("status that is not json has unknown errors", errorsOf("boom"), null);
const errorLines = (status) => sections({ status, versions: [], core: [], log: [] })[0].lines;
eq("none is said only when the window answered", [errorLines('{"errors":[]}'), errorLines("connection refused"), errorLines("")],
  [["None"], ["Could not read the window's status"], ["Could not read the window's status"]]);
eq("sections are in order", sections({ status: '{"errors":[]}', versions: ["v"], core: ["c"], log: ["l"] }).map((s) => s.title), ["Errors", "Versions", "Core", "Window", "Log"]);

// files
const text = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const keys = JSON.parse(text("keys.json")).global;
const bound = Object.values(keys).filter((a) => typeof a === "string" && a.startsWith("dactyl-topbar.")).map((a) => a.split(".")[1]);
const wanted = ["undo_close", "unread", "fullscreen", "close_window", "install_update", "relaunch_idle", "float", "float_min", "float_min_all", "diagnostics", "quick_look", "leader"];
eq("the new keys are bound", wanted.filter((c) => !bound.includes(c)), []);

// the confirm dialog
const kept = {};
const opened = [];
globalThis.H = {
  shared: (k) => kept[k] ?? null, setShared: (k, v) => { kept[k] = v; }, run: (name, args) => opened.push([name, args]), notify: () => {},
  exec: async () => ({ code: 1, stdout: "", stderr: "" }), readTextFile: async () => null, updates: () => ({ app: { ready: "2.0" } }),
  layoutOptions: () => ({}), appHome: () => "/a", home: () => "/h", spaces: () => [], panes: () => [], terminals: () => [], focused: () => null,
};
const { ExtraCommands } = await fakeHost()("dactyl-extra.js");
for (const [command, title, then] of [["close_window", "Close window?", "window.close"], ["install_update", "Install update", "app.update"], ["relaunch_idle", "Relaunch when idle", "dactyl-topbar.relaunch_go"]]) {
  opened.length = 0;
  delete kept["dactyl.confirm"];
  new ExtraCommands().run(command, {});
  for (let i = 0; i < 20; i++) await new Promise((done) => setImmediate(done));
  eq(`${command} asks first`, [opened, kept["dactyl.confirm"]?.title, kept["dactyl.confirm"]?.command], [[["mod.open", { name: "dactyl-confirm" }]], title, then]);
}

// check for updates answers every time
const updater = { out: "", code: 0 };
const said = [];
Object.assign(globalThis.H, { notify: (n) => said.push([n.title, n.level]), updates: () => null, readTextFile: async (p) => (p.endsWith("/updater") && updater.out !== null ? "/u/update.py" : null), exec: async () => ({ code: updater.code, stdout: updater.out ?? "", stderr: "no network" }) });
for (const [name, state, want] of [
  ["the latest version", { out: '{"kind":"release","installed":"1.0","latest":"1.0","available":false}', code: 0 }, ["Up to date", "success"]],
  ["a check that fails", { out: "", code: 1 }, ["Could not check for updates", "error"]],
  ["a copy with no updater", { out: null, code: 0 }, ["Check for updates", "info"]],
]) {
  said.length = 0;
  Object.assign(updater, state);
  new ExtraCommands().run("install_update", {});
  for (let i = 0; i < 20; i++) await new Promise((done) => setImmediate(done));
  eq(`check for updates: ${name}`, said, [want]);
}

eq("sequences default file has none bound", JSON.parse(text("assets/sequences.json")), { sequences: {}, modes: {} });
eq("no key is taken from a plain ctrl letter", Object.keys(keys).filter((k) => /^ctrl-[a-z]$/.test(k)), []);

finish();
