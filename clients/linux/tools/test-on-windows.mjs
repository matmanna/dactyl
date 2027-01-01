// run: node clients/linux/tools/test-on-windows.mjs
// the window's views as they run on windows: C:\ is a scratch folder, git is the real one and the rest are stand-ins
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, writeFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { check, eq, fakeHost, finish } from "./harness.mjs";
import { splitTyped, windowsQuote, windowsCd, notTyped, parseDir, joinPath, within, samePath, splitPath, fullPath } from "../shared/dactyl-paths.js";
import { folderFor, folderAfter, settingBase, worktreeAt, parseWorktrees, gitError } from "../shared/dactyl-worktrees.js";
import { candidates, resolve } from "../mods/dactyl-quicklook/scan.js";
import { placesOn, chosen, withCore } from "../mods/dactyl-core-switch/core-setting.js";

const HOME = "C:\\Users\\A Person";

// what is typed
const typed = (q, cwd = "C:\\work\\app") => { const r = splitTyped(q, HOME, cwd); return r && [r.dir, r.rest]; };
eq("a drive", [typed("C:"), typed("d:\\"), typed("C:\\Us"), typed("C:/Users/x/a")], [["C:\\", ""], ["d:\\", ""], ["C:\\", "Us"], ["C:\\Users\\x", "a"]]);
eq("home, with either slash", [typed("~"), typed("~\\pro"), typed("~/pro/x")], [[HOME, ""], [HOME, "pro"], [`${HOME}\\pro`, "x"]]);
eq("from the folder the pane is in", [typed(".\\src\\m"), typed("..\\si"), typed(".."), typed("..\\..\\..\\..\\x")], [["C:\\work\\app\\src", "m"], ["C:\\work", "si"], ["C:\\work", ""], ["C:\\", "x"]]);
eq("from the top of its drive", [typed("\\tools\\a", "D:\\x"), typed("/tools", "")], [["D:\\tools", "a"], ["C:\\", "tools"]]);
eq("a network folder keeps its server and share", typed("\\\\nas\\media\\a\\..\\b"), ["\\\\nas\\media\\", "b"]);
eq("a word is not a path", [typed("main"), typed("src\\main"), typed("..", "")], [null, null, null]);
eq("on linux a backslash is part of a name", splitTyped("~/a\\b", "/home/u", "/w"), { dir: "/home/u", rest: "a\\b" });

// what goes into the terminal
const PATHS = ["src\\main.rs", "a b.txt", "it's [x].txt", "R&D", "50%.txt", "$(calc)", "caf\u00e9 \u2019.txt", "-x", "C:\\"];
eq("powershell", PATHS.map((p) => windowsQuote(p, "pwsh")), ["src\\main.rs", "'a b.txt'", "'it''s [x].txt'", "'R&D'", "'50%.txt'", "'$(calc)'", "'caf\u00e9 \u2019\u2019.txt'", "'-x'", "C:\\"]);
eq("cmd, and a program that is no shell", PATHS.map((p) => windowsQuote(p, "cmd")), PATHS.map((p, i) => (i === 0 || i === 8 ? p : `"${p}"`)));
eq("the same with no name", PATHS.map((p) => windowsQuote(p)), PATHS.map((p) => windowsQuote(p, "cmd")));
eq("git's bash", ["a b.txt", "src\\main.rs", "a.txt"].map((p) => windowsQuote(p, "bash")), ["'a b.txt'", "'src\\main.rs'", "a.txt"]);
eq("change folder", ["pwsh", "powershell", "cmd", "bash", "nu", "elvish", "xonsh", "ion"].map((s) => windowsCd("D:\\a [b]", s)),
  ["cd -LiteralPath 'D:\\a [b]'", "cd -LiteralPath 'D:\\a [b]'", 'cd /d "D:\\a [b]"', "cd -- 'D:\\a [b]'", "cd 'D:\\a [b]'", "cd 'D:\\a [b]'", "cd r'D:\\a [b]'", 'cd "D:\\a [b]"']);
eq("shells that read \\U", ["nu", "elvish", "xonsh"].map((s) => ["C:\\Users\\u", "C:\\it's", "\\\\nas\\a b\\"].map((p) => windowsQuote(p, s))),
  [["'C:\\Users\\u'", '"C:\\\\it\'s"', "'\\\\nas\\a b\\'"], ["'C:\\Users\\u'", "'C:\\it''s'", "'\\\\nas\\a b\\'"], ["r'C:\\Users\\u'", 'r"C:\\it\'s"', "r'\\\\nas\\a b'"]]);
const refused = (path, shell) => { try { return windowsQuote(path, shell); } catch { return null; } };
eq("a quote in a path is refused by every shell", ["cmd", "pwsh", "bash", "nu", ""].map((s) => [refused('a" & calc & "', s), Boolean(notTyped('a"b', true, s))]), Array(5).fill([null, true]));
eq("cmd gets no %NAME%", [notTyped("a%PATH%b", true, "cmd"), notTyped("50%.txt", true, "cmd"), notTyped("a%PATH%b", true, "pwsh"), notTyped('a"%PATH%', false, "bash"), notTyped("a\nb")].map(Boolean), [true, false, false, false, true]);

// paths
eq("joined", [joinPath("C:\\", "a"), joinPath("C:\\a", "b"), joinPath("/", "a"), joinPath("/a", "b")], ["C:\\a", "C:\\a\\b", "/a", "/a/b"]);
eq("within", [within("C:\\w\\shop", "c:/W/shop/src"), within("C:\\w\\shop", "C:\\w\\shopping"), within("/w/shop", "/w/shop/a"), within("/w/shop", "/W/shop"), within("/w", null), within("D:\\", "d:/src"), within("D:\\", "C:\\src"), within("/", "/a")], [true, false, true, false, false, true, false, true]);
eq("the same folder", [samePath("C:/w/Shop", "C:\\w\\shop"), samePath("/w/Shop", "/w/shop"), samePath("/a", "/a")], [true, false, true]);
eq("split", [splitPath("C:\\w\\shop"), splitPath("/w/a\\b")], [["C:/w", "shop"], ["/w", "a\\b"]]);
eq("a folder written in full", ["C:\\trees", "D:/trees", "~\\trees", "\\\\nas\\trees", "trees", "/trees"].map((t) => fullPath(t, true)).concat(["/t", "~/t", "C:\\t"].map((t) => fullPath(t, false))), [true, true, true, true, false, false, true, true, false]);
eq("a folder's list", parseDir("a b\r\n.git\r\n/\r\nREADME.md\r\n"), [{ name: "a b", dir: true }, { name: ".git", dir: true }, { name: "README.md", dir: false }]);
eq("one with no folders, and an empty one", [parseDir("/\r\na\r\n"), parseDir("/\r\n")], [[{ name: "a", dir: false }], []]);

// worktrees
const trees = parseWorktrees("worktree C:/w/shop\nHEAD 1111111111\nbranch refs/heads/main\n\nworktree C:/w/shop.worktrees/feat-x\nHEAD 1111111111\nbranch refs/heads/feat/x\n\n", true);
eq("git's / become \\", trees.map((w) => w.path), ["C:\\w\\shop", "C:\\w\\shop.worktrees\\feat-x"]);
eq("the worktree a pane is in", ["C:\\w\\shop\\src", "c:\\W\\shop.worktrees\\feat-x", "C:\\w\\shopping"].map((p) => worktreeAt(trees, p)?.branch ?? null), ["main", "feat/x", null]);
eq("a new one's folder", [folderFor("C:\\w\\shop", "feat/x"), folderFor("C:\\w\\shop\\.git", "x"), folderFor("C:\\w\\shop", "x", "D:/trees/"), folderFor("C:\\w\\shop", "x", ".trees"), folderFor("C:\\shop", "x"),
  folderFor("\\\\nas\\code\\shop", "x"), folderFor("C:\\shop", "x", "//nas/trees")],
  ["C:\\w\\shop.worktrees\\feat-x", "C:\\w\\shop.worktrees\\x", "D:\\trees\\shop\\x", "C:\\w\\shop\\.trees\\shop\\x", "C:\\shop.worktrees\\x",
    "\\\\nas\\code\\shop.worktrees\\x", "\\\\nas\\trees\\shop\\x"]);
eq("a repository at the top of a drive or a share", ["D:\\", "D:\\.git", "\\\\nas\\code\\"].flatMap((m) => [folderFor(m, "x"), folderFor(m, "x", "C:\\trees")]),
  ["D:\\.worktrees\\x", "C:\\trees\\D\\x", "D:\\.worktrees\\x", "C:\\trees\\D\\x", "\\\\nas\\code\\.worktrees\\x", "C:\\trees\\code\\x"]);
const network = "worktree //nas/code/shop\nHEAD 1111111111\nbranch refs/heads/main\n\n";
eq("a network folder is matched on windows", [worktreeAt(parseWorktrees(network, true), "\\\\nas\\code\\shop\\src")?.branch, parseWorktrees(network)[0].path, folderAfter("\\\\nas\\t\\x", "x", "y")], ["main", "//nas/code/shop", "\\\\nas\\t\\y"]);
eq("a renamed one's", [folderAfter("C:\\w\\shop.worktrees\\feat-x", "feat/x", "fix/y"), folderAfter("C:\\w\\other", "feat/x", "fix/y")], ["C:\\w\\shop.worktrees\\fix-y", "C:\\w\\other"]);
eq("the folder in settings", ["~\\trees", "~/trees", "D:\\t", "/t", "t"].map((d) => settingBase(JSON.stringify({ worktrees: { directory: d } }), HOME)), [`${HOME}\\trees`, `${HOME}/trees`, "D:\\t", "", ""]);
eq("no git, as env says it", ["env: 'git': No such file or directory\n", "env: \u2018git\u2019: No such file or directory\n", "env: git: No such file or directory\n"].map((stderr) => gitError({ stderr })), Array(3).fill("Git is not installed"));

// quick look
eq("paths on the screen", candidates(["error in src\\main.rs:12:3 C:\\w\\a.txt", "C:/w/b.txt and .\\run.ps1 ~\\c.md", "\\\\evil\\share\\x.txt //evil/share/y"], true).map((c) => c.value),
  ["src\\main.rs", "C:\\w\\a.txt", "C:/w/b.txt", ".\\run.ps1", "~\\c.md"]);
eq("where they are", ["src\\main.rs", ".\\run.ps1", "~/c.md", "D:/x"].map((p) => resolve(p, "C:\\w\\", HOME)), ["C:\\w\\src\\main.rs", "C:\\w\\run.ps1", `${HOME}\\c.md`, "D:\\x"]);

// the core
const places = placesOn(true, `${HOME}\\.herdr-app-dactyl`, HOME);
eq("no setting means dactyl-core", [chosen("{}", places).id, chosen(withCore("{}", "herdr", places), places).id, withCore(withCore("{}", "herdr", places), "dactyl", places)], ["dactyl", "herdr", "{}\n"]);

// the views
const out = realpathSync(mkdtempSync(join(tmpdir(), "on-windows-")));
process.on("exit", () => rmSync(out, { recursive: true, force: true }));
for (const k of Object.keys(process.env)) if (k.startsWith("GIT_")) delete process.env[k];
writeFileSync(join(out, "global"), "[user]\nname = a\nemail = a@example.com\n[init]\ndefaultBranch = main\n");
Object.assign(process.env, { HOME: out, GIT_CONFIG_GLOBAL: join(out, "global"), GIT_CONFIG_SYSTEM: "/dev/null", GIT_CEILING_DIRECTORIES: out });
const here = (path) => join(out, path.replace(/\\/g, "/").replace(/^c:/i, "c"));
const there = (text) => text.replaceAll(`${out}/c`, "C:");
const put = (path, text = "") => { mkdirSync(join(here(path), ".."), { recursive: true }); writeFileSync(here(path), text); };
mkdirSync(here(HOME), { recursive: true });

const world = { ran: [], done: [], told: [], shared: {}, git: true, live: ["t1"], held: null, clipboard: null, program: "pwsh" };
const missing = (name) => { throw new Error(`cannot run ${name}: program not found`); };
const PROGRAMS = {
  git: (args, cwd) => {
    if (!world.git) missing("git");
    if (world.held && world.live.includes("t2") && args.some((a) => ["move", "remove"].includes(a))) return { code: 128, stdout: "", stderr: `fatal: failed to move '${world.held}': Permission denied\n` };
    const r = spawnSync("git", args.map((a) => (/^C:/.test(a) ? here(a) : a)), { cwd, encoding: "utf8" });
    return { code: r.status, stdout: there(r.stdout), stderr: there(r.stderr) };
  },
  cmd: (args, cwd) => {
    if (args.at(-1) === "ver") return "\r\nMicrosoft Windows [Version 10.0.20348.2700]\r\n";
    if (args.at(-1) !== "%SystemRoot%\\System32\\chcp.com 65001>nul&dir /b /on /ad-s&echo /&dir /b /on /a-d-s") throw new Error(`cmd ${args}`);
    const all = readdirSync(cwd, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : 1));
    return [...all.filter((x) => x.isDirectory()), { name: "/" }, ...all.filter((x) => !x.isDirectory())].map((x) => `${x.name}\r\n`).join("");
  },
  tasklist: () => '"dactyl-core.exe","4711","Console","1","12,345 K"\r\n',
  powershell: (args) => (/dactyl\\app\\herdr-app\.exe'\) status$/.test(args.at(-1)) ? '{"errors": ["x"]}' : null),
  explorer: () => ({ code: 1, stdout: "", stderr: "" }), rundll32: () => "",
};
globalThis.H = {
  checking: () => false, layoutOptions: () => ({}), settings: () => ({}), window: () => ({ platform: "windows" }), props: () => ({ overlay: "o" }), theme: () => ({ foreground: "#ffffff" }),
  home: () => HOME, appHome: () => `${HOME}\\.herdr-app-dactyl`, layout: () => ({}), machines: () => [], agents: () => [], keys: () => [],
  readTextFile: async (path) => {
    if (world.denied && path.startsWith(world.denied)) throw new Error("Access is denied. (os error 5)");
    const at = here(path);
    if (!existsSync(at)) return null;
    if (!statSync(at).isFile()) throw new Error("Not a regular file");
    return readFileSync(at, "utf8");
  },
  exec: async (command, args, { cwd } = {}) => {
    world.ran.push([command, args, cwd]);
    const r = (PROGRAMS[command] ?? (() => missing(command)))(args, cwd ? here(cwd) : undefined);
    return typeof r === "string" ? { code: 0, stdout: r, stderr: "" } : r;
  },
  hc: async (args) => { world.done.push(["hc", args]); return { code: 0, stdout: '{"pid": 4711, "version": "0.1.23", "live": 2}', stderr: "" }; },
  spaces: () => world.spaces, panes: () => world.panes, terminals: () => world.live.map((address) => ({ address, state: "live", program: { shell: true } })), focused: () => ({ space: "s1", pane: "p1", terminal: "t1", cwd: world.panes[0].cwd }),
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; }, notify: (n) => world.told.push(n), closeOverlay: () => {},
  run: (command, args) => { world.done.push([command, args]); if (command.startsWith("dactyl-topbar.")) commands.run(command.slice(14), cx); if (command === "space.close") setTimeout(() => { world.live = ["t1"]; }, 20); }, updates: () => ({ app: { version: "0.1.21" } }),
};
const { now } = Date;
let ahead = 0;
Date.now = () => now() + ahead;
let jobs = [];
const cx = { notify() {}, bind_keys() {}, stop_propagation() {}, focus_handle: () => ({ focus() {} }), timer: { after() {}, every() {} }, write_to_clipboard: (t) => { world.clipboard = t; },
  spawn: (f) => { jobs.push(f({ ...cx, sleep: () => new Promise((r) => setTimeout(r, 1)) })); } };
const settle = async () => { while (jobs.length) { const now = jobs; jobs = []; await Promise.all(now); } };
const at = (cwd) => {
  world.panes = [{ pane: "p1", tab: "b1", terminal: "t1", cwd, program: { shell: true, name: world.program } }];
  world.spaces = [{ id: "s1", active: true, name: "shop", folder: cwd, machine: null, tabs: [{ id: "b1", active: true }] }];
};

const go = fakeHost({ "main.js": "mods/dactyl-go/main.js", "paths.js": "mods/dactyl-go/paths.js" });
const list = fakeHost({ "main.js": "mods/dactyl-worktrees/main.js" });
for (const load of [go, list]) {
  (await load("gpui.js")).InputState.new = ({ value = "" } = {}) => ({ on() {}, value: () => value, set_value: (v) => { value = v; }, focus() {}, set_selected_range() {} });
}
const Go = (await go("main.js")).default;
const List = (await list("main.js")).default;
const commands = Object.create((await list("dactyl-extra.js")).ExtraCommands.prototype);
const open = async (View, mode) => {
  world.ran = [];
  world.done = [];
  world.shared["dactyl.go.mode"] = mode && { mode, at: Date.now() };
  const view = new View();
  view.init(null, cx);
  await settle();
  return view;
};
const ask = async (view, query) => { view.input.set_value(query); view.query = query; view.list(cx); await settle(); return view.rows().map((r) => r.e.title); };

for (const f of ["src\\main.rs", "docs\\a b.txt", "node_modules\\x.js", "R&D\\one.txt"]) put(`C:\\work\\shop\\${f}`);
at("C:\\work\\shop");

let view = await open(Go, "dir");
eq("go to directory lists the folders of the pane's one", view.rows().map((r) => r.e.title), ["C:\\work\\shop", "C:\\work\\shop\\R&D", "C:\\work\\shop\\docs", "C:\\work\\shop\\node_modules", "C:\\work\\shop\\src"]);
const listing = world.ran.filter(([c]) => c === "cmd");
check("cmd is started in the folder, and gets no path", listing.length === 1 && listing[0][2] === "C:\\work\\shop" && !listing[0][1].join().includes("work"));
eq("a drive that is typed", await ask(view, "C:\\"), ["C:\\", "Users\\", "work\\"]);
eq("a folder with either slash", [await ask(view, "C:\\work\\shop\\doc"), await ask(view, "C:/work/shop/R&D/")], [["docs\\"], ["C:\\work\\shop\\R&D"]]);
await ask(view, "C:\\wo");
view.descend(cx);
await settle();
eq("tab goes into it", [view.query, view.rows().map((r) => r.e.title)], ["C:\\work\\", ["C:\\work", "shop\\"]]);
eq("a network folder is not listed", await ask(view, "\\\\nas\\media\\"), ["\\\\nas\\media\\"]);
for (const [program, says] of [["pwsh", "cd -LiteralPath 'C:\\work\\shop\\R&D'"], ["cmd", 'cd /d "C:\\work\\shop\\R&D"']]) {
  world.program = program;
  at("C:\\work\\shop");
  view = await open(Go, "dir");
  await ask(view, "C:\\work\\shop\\R");
  view.runAt(0, cx);
  await settle();
  eq(`enter changes the folder of ${program}`, world.done, [["hc", ["send", "t1", says]]]);
}

world.program = "powershell";
at("C:\\work\\shop");
view = await open(Go, "path");
eq("insert path without a repository, outside home", view.rows().map((r) => r.e.title), ["R&D", "docs", "src"]);
eq("a folder with a slash", await ask(view, ".\\docs/"), ["C:\\work\\shop\\docs", "a b.txt"]);
view.runAt(1, cx);
await settle();
eq("enter pastes it quoted", [world.clipboard, world.done.at(-1)[0]], ["'C:\\work\\shop\\docs\\a b.txt'", "terminal.paste"]);
const { filesBelow, programName } = await go("dactyl-host.js");
put("C:\\work\\shop\\a\\b\\c\\d\\e.txt");
eq("four folders deep in the home folder", (await filesBelow(here("C:\\work\\shop"), 100)).sort(), ["R&D", "R&D/one.txt", "a", "a/b", "a/b/c", "a/b/c/d", "docs", "docs/a b.txt", "src", "src/main.rs"]);
eq("and no more than asked for", (await filesBelow(here("C:\\work\\shop"), 3)).length, 3);

// a repository
const G = (...args) => { const r = spawnSync("git", args, { cwd: here("C:\\work\\shop"), encoding: "utf8" }); if (r.status !== 0) throw new Error(r.stderr); return r.stdout; };
for (const args of [["init", "-q"], ["add", "docs", "src"], ["commit", "-qm", "one"]]) G(...args);
view = await open(Go, "path");
eq("insert path in a repository", [view.rows().map((r) => r.e.title).sort(), (await ask(view, "src/ma"))[0]], [["R&D\\one.txt", "a\\b\\c\\d\\e.txt", "docs\\a b.txt", "node_modules\\x.js", "src\\main.rs"], "src\\main.rs"]);

put("C:\\work\\shop\\caf\u00e9 & %PATH%.txt");
world.program = "cmd";
at("C:\\work\\shop");
view = await open(Go, "path");
eq("a name with other letters is itself", await ask(view, "caf"), ["caf\u00e9 & %PATH%.txt"]);
world.clipboard = null;
view.runAt(0, cx);
await settle();
eq("and cmd does not get its %PATH%", [world.clipboard, world.told.at(-1)?.title], [null, "Path not typed"]);
rmSync(here("C:\\work\\shop\\caf\u00e9 & %PATH%.txt"));
world.program = "powershell";
at("C:\\work\\shop");

view = await open(List);
eq("the worktrees", view.rows().map((r) => [r.title, view.detail(r, view.occupied())]), [["main", "3 changes, Here"]]);
view.go({ kind: "add", title: "fix/one", branch: { name: "fix/one", from: null, fresh: true } }, cx);
await settle();
const one = "C:\\work\\shop.worktrees\\fix-one";
eq("a new one opens in its folder", [view.problem, world.done.at(-1)], ["", ["space.new", { name: "fix/one", folder: one, machine: "" }]]);
world.panes.push({ pane: "p2", tab: "b2", terminal: "t2", cwd: `${one}\\docs`, program: {} });
world.spaces.push({ id: "s2", name: "fix/one", named: true, folder: one, machine: null, tabs: [{ id: "b2" }] });
view = await open(List);
eq("it is listed, open", view.rows().map((r) => [r.title, view.detail(r, view.occupied())]), [["main", "3 changes, Here"], ["fix/one", "Open"]]);
view.runAt(1, cx);
eq("and its session is shown", world.done.at(-1), ["space.select", { id: "s2" }]);
const rename = async (name) => { view.act.input.set_value(name); view.finishRename(cx); await settle(); };
world.denied = "C:\\work\\shop.worktrees\\ten";
view.rename(1, cx);
await rename("ten");
check("so does one that cannot be looked at", /already a folder/.test(view.problem), view.problem);
world.denied = null;
view.refuse("", cx);
put("C:\\work\\shop.worktrees\\two\\x");
view.rename(1, cx);
await rename("two");
eq("a folder that is there stops a rename", view.problem, "There is already a folder called two");
setTimeout(() => { world.panes[1].cwd = "C:\\work\\shop.worktrees\\three\\docs"; }, 5);
await rename("three");
eq("a rename moves its folder", [view.problem, G("worktree", "list").split("\n").filter(Boolean).map((l) => l.split("/").at(-1).split(" ")[0]), world.done.at(-1)], ["", ["shop", "three"], ["space.rename", { id: "s2", name: "three" }]]);
const three = "C:\\work\\shop.worktrees\\three";
world.live = ["t1", "t2"];
world.panes[1].cwd = `${three}\\docs`;
world.spaces[1].name = "three";
world.held = three;
view = await open(List);
view.rename(1, cx);
await rename("four");
eq("windows does not move a folder that is in use", view.problem, "Its folder is in use. Close the session in it first.");
view = await open(List);
view.remove(1, cx);
await settle();
put(`${three}\\new.txt`);
ahead += 1000;
view.remove(1, cx);
await settle();
eq("a change made since stops the deletion, and the session stays", [view.problem, world.live, existsSync(here(three))], ["It has changes that are not committed", ["t1", "t2"], true]);
rmSync(here(`${three}\\new.txt`));
const inThree = (...args) => { const r = spawnSync("git", args, { cwd: here(three), encoding: "utf8" }); if (r.status !== 0) throw new Error(r.stderr); return r.stdout.trim(); };
const refusedFor = async (name, says, before, after) => {
  view = await open(List);
  view.remove(1, cx);
  await settle();
  before();
  ahead += 1000;
  view.remove(1, cx);
  await settle();
  after();
  eq(`${name}: git is not started to delete, and the session stays`, [view.problem, world.live, existsSync(here(three)), world.ran.some(([, args]) => args.includes("remove"))], [says, ["t1", "t2"], true, false]);
};
await refusedFor("locked since", "This worktree is locked", () => G("worktree", "lock", here(three)), () => G("worktree", "unlock", here(three)));
await refusedFor("a folder that cannot be read", "Its folder cannot be read", () => { world.denied = three; }, () => { world.denied = null; });
const link = here(`${three}\\.git`);
const linked = readFileSync(link);
await refusedFor("a folder that is another repository by now", "Its folder is no longer this worktree", () => { rmSync(link); inThree("init", "-q"); }, () => { rmSync(link, { recursive: true }); writeFileSync(link, linked); });
const SUB = "It has submodules, and git cannot move or delete a worktree with those";
const modules = join(inThree("rev-parse", "--absolute-git-dir"), "modules");
await refusedFor("the submodules git keeps for it", SUB, () => mkdirSync(modules), () => rmSync(modules, { recursive: true }));
inThree("update-index", "--add", "--cacheinfo", `160000,${inThree("rev-parse", "HEAD")},docs/caf\u00e9`);
inThree("commit", "-qm", "a submodule");
put(`${three}\\docs\\caf\u00e9\\.git`, "gitdir: nowhere");
await refusedFor("a submodule that is there", SUB, () => {}, () => rmSync(here(`${three}\\docs\\caf\u00e9\\.git`)));
view = await open(List);
view.remove(1, cx);
await settle();
ahead += 1000;
view.remove(1, cx);
await settle();
eq("the session is closed before its folder is deleted", [view.problem, world.live, existsSync(here(three))], ["", ["t1"], false]);
put("C:\\work\\shop\\.git\\hooks\\reference-transaction.exe", "MZ");
const { branchPrograms } = await list("dactyl-git.js");
eq("a hook of the repository is found, as a program too", await branchPrograms({ cwd: "C:\\work\\shop" }), ["reference-transaction"]);
world.git = false;
view = await open(List);
check("without git the list says so", view.state === "Git is not installed", view.state);
view = await open(Go, "path");
eq("and insert path lists the folder", view.rows().map((r) => r.e.title), ["R&D", "a", "docs", "src"]);

// the rest
const { openOutside } = await list("dactyl-desktop.js");
const started = async (target) => { world.ran = []; await openOutside(target); return world.ran.at(-1).slice(0, 2).flat(); };
eq("a link", await started("https://example.com/a?b=c&d"), ["rundll32", "url.dll,FileProtocolHandler", "https://example.com/a?b=c&d"]);
// what powershell is given: the path after a script that is the same for every one
const shown = async (target) => { await started(target); const [command, args] = world.ran[0]; return { command, script: args.at(-2), word: args.at(-1), path: decodeURIComponent(args.at(-1)), then: world.ran.slice(1).map((r) => r.slice(0, 2).flat()) }; };
const { powershell } = PROGRAMS;
PROGRAMS.powershell = () => "";
const aFile = await shown("file:///C:/work/shop/docs/a%20b.txt"), aFolder = await shown("C:\\work\\shop\\docs");
eq("a folder is opened, a file is shown in its own", [aFolder, aFile].map((x) => [x.command, x.path, x.script.includes("SHOpenFolderAndSelectItems"), x.then]),
  [["powershell", "C:\\work\\shop\\docs", false, []], ["powershell", "C:\\work\\shop\\docs\\a b.txt", true, []]]);
const ODD = ["a,b.txt", "it's.txt", "\u2018x\u2019.txt", "50% %PATH%.txt", "R&D.txt", "[a] (b) {c}.txt", "$(calc);`x`.txt", "#1 !~*.txt", "caf\u00e9 \u2603 \u65e5\u672c \ud83d\ude00.txt"];
for (const name of ODD) put(`C:\\work\\odd, ${name}\\${name}`);
const odd = [];
for (const name of ODD) odd.push(await shown(`C:\\work\\odd, ${name}\\${name}`), await shown(`C:\\work\\odd, ${name}`));
eq("any name gets there whole", odd.map((x) => x.path), ODD.flatMap((name) => [`C:\\work\\odd, ${name}\\${name}`, `C:\\work\\odd, ${name}`]));
eq("as one plain word, and never in the script", odd.filter((x) => !/^[A-Za-z][\w.%-]*$/.test(x.word) || ![aFile.script, aFolder.script].includes(x.script)), []);
const fallen = async () => [(await shown("C:\\work\\shop\\docs\\a b.txt")).then, (await shown("C:\\work\\shop\\docs")).then, (await shown("C:\\top.txt")).then];
const INSTEAD = [[["explorer", "C:\\work\\shop\\docs"]], [["explorer", "C:\\work\\shop\\docs"]], [["explorer", "C:\\"]]];
PROGRAMS.powershell = () => ({ code: 1, stdout: "", stderr: "" });
eq("when that fails, explorer opens the folder", await fallen(), INSTEAD);
PROGRAMS.powershell = () => missing("powershell");
eq("and without powershell too", await fallen(), INSTEAD);
PROGRAMS.powershell = powershell;
eq("nothing else is", await Promise.all(["file://nas/x", "ms-settings:about", "calc.exe"].map((t) => openOutside(t).then(() => "opened", () => "no"))), ["no", "no", "no"]);
eq("a program's name", await programName(4711), "dactyl-core");
const { windowsReduced } = await list("dactyl-motion.js");
eq("animation effects", ["9E3E078012000000", "9012038010000000"].map((m) => windowsReduced(`\r\n    UserPreferencesMask    REG_BINARY    ${m}\r\n`)).concat(windowsReduced("")), [false, true, false]);

const settings = fakeHost(Object.fromEntries(["system.js", "rows-system.js"].map((f) => [f, `mods/dactyl-settings/${f}`])));
const made = [];
const { systemRows } = await settings("rows-system.js");
systemRows({ system: null, read: (_k, v) => v, version: "0.1.0", person: {} }, made, (_s, id, title, control) => made.push({ id, title, ...control }));
world.shared.layout = "dactyl";
world.ran = [];
made.find((r) => r.id === "copy_debug").press(cx);
await settle();
eq("the text for a bug report", world.clipboard.split("\n"), ["Dactyl 0.1.0", "herdr-app 0.1.21", "dactyl-core 0.1.23", `system Windows 10.0.20348.2700 ${process.arch}`, "layout dactyl", "2 sessions, 2 running programs, 0 other machines", "1 window error"]);
finish();
