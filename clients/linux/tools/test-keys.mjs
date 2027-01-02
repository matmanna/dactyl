// run: node clients/linux/tools/test-keys.mjs
import { readFileSync, writeFileSync, mkdtempSync, rmSync, readdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { cyclePane, newPane, bestFit, gridSize, NavHistory } from "../shared/dactyl-nav.js";
import { Grid, CopyMode, keyToken, move, search, findChar } from "../mods/dactyl-copy-mode/motions.js";
import { scoreEntry } from "../shared/dactyl-match.js";
import { folderName, tilde } from "../shared/dactyl-bar.js";
import { shellQuote, typable, splitTyped, parseLs } from "../shared/dactyl-paths.js";
import { order } from "../mods/dactyl-go/paths.js";
import { eq, fakeHost, finish } from "./harness.mjs";

const here = new URL("..", import.meta.url);
const text = (path) => readFileSync(new URL(path, here), "utf8");

// panes
eq("next pane wraps", cyclePane(["a", "b", "c"], "c", 1), "a");
eq("previous pane wraps", cyclePane(["a", "b", "c"], "a", -1), "c");
eq("one pane has no next", cyclePane(["a"], "a", 1), null);
eq("unknown focus goes to the first pane", cyclePane(["a", "b"], null, 1), "a");
eq("split finds the pane it made", newPane(["a", "b"], ["a", "x", "b"]), "x");
eq("split made nothing yet", newPane(["a", "b"], ["a", "b"]), null);
eq("wide pane splits right", bestFit(200, 50), "right");
eq("tall pane splits down", bestFit(80, 50), "down");
eq("square pane in pixels splits right", bestFit(105, 50), "right");
eq("unknown size splits right", bestFit(0, 0), "right");
eq("grid size counts wide cells", gridSize({ len: 40 }, { total: 900, rows: [{ cells: [{ text: "a", wide: false }, { text: "\u4e2d", wide: true }] }] }), { cols: 3, rows: 40 });
eq("alternate screen uses the row total", gridSize(null, { total: 24, rows: [{ cells: Array(80).fill({ text: "", wide: false }) }] }), { cols: 80, rows: 24 });

// navigate back and forward
const place = (pane) => ({ space: "s", tab: "t", pane });
const nav = new NavHistory();
for (const p of ["a", "b", "c"]) nav.observe(place(p), 0);
eq("back goes to the pane before", nav.back(null, 1000)?.pane, "b");
nav.observe(place("x"), 1100);
eq("a pane passed on the way is ignored", nav.list.map((e) => e.pane), ["a", "b", "c"]);
nav.observe(place("b"), 1200);
eq("back again", nav.back(null, 2000)?.pane, "a");
nav.observe(place("a"), 2100);
eq("back at the start does nothing", nav.back(null, 3000), null);
eq("forward returns", nav.forward(null, 3000)?.pane, "b");
nav.observe(place("b"), 3100);
nav.observe(place("d"), 9000);
eq("a new focus drops the forward entries", nav.list.map((e) => e.pane), ["a", "b", "d"]);
eq("forward at the end does nothing", nav.forward(null, 9100), null);
eq("back skips a closed pane", nav.back(new Set(["a", "d"]), 9200)?.pane, "a");
const late = new NavHistory();
late.observe(place("a"), 0);
late.observe(place("b"), 0);
late.back(null, 0);
late.observe(place("z"), 5000);
eq("a jump that never lands is forgotten", late.list.map((e) => e.pane), ["a", "z"]);

// copy mode
const screen = [
  "$ git status --short",
  " M src/main.rs",
  "?? notes (draft).md",
  "",
  "fn main() { call(a[1]); }",
  "last line",
];
const cells = (line) => [...line.padEnd(30, " ")].map((ch) => ({ text: ch === " " ? "" : ch, wide: false }));
const read = (from, count) => ({ total: screen.length, rows: screen.slice(from, from + count).map((l) => ({ cells: cells(l), wrapped: false })) });
const g = new Grid(read);
const view = { top: 0, len: 6 };
const at = (row, col) => ({ row, col });
eq("w moves to the next word", move(g, at(0, 0), "word_forward", view), at(0, 2));
eq("w stops at punctuation", move(g, at(0, 6), "word_forward", view), at(0, 13));
eq("w stops inside punctuation and letters", move(g, at(0, 13), "word_forward", view), at(0, 15));
eq("W skips punctuation", move(g, at(0, 13), "big_word_forward", view), at(1, 1));
eq("w crosses to the next line", move(g, at(0, 15), "word_forward", view), at(1, 1));
eq("b moves to the word start", move(g, at(0, 8), "word_backward", view), at(0, 6));
eq("b crosses to the line before", move(g, at(1, 1), "word_backward", view), at(0, 15));
eq("e moves to the word end", move(g, at(0, 2), "word_end", view), at(0, 4));
eq("E moves to the big word end", move(g, at(0, 13), "big_word_end", view), at(0, 19));
eq("$ moves to the last character", move(g, at(1, 0), "line_end", view), at(1, 13));
eq("^ moves to the first character", move(g, at(1, 9), "line_first_non_blank", view), at(1, 1));
eq("0 moves to the first column", move(g, at(1, 9), "line_start", view), at(1, 0));
eq("right stops at the line end", move(g, at(5, 8), "right", view), at(5, 8));
eq("up stops at the top", move(g, at(0, 3), "up", view), at(0, 3));
eq("G moves to the last row", move(g, at(0, 3), "history_bottom", view), at(5, 0));
eq("H moves to the top of the view", move(g, at(4, 3), "screen_top", { top: 2, len: 3 }), at(2, 3));
eq("M moves to the middle of the view", move(g, at(0, 3), "screen_middle", { top: 2, len: 3 }), at(3, 3));
eq("L moves to the bottom of the view", move(g, at(0, 3), "screen_bottom", { top: 2, len: 3 }), at(4, 3));
eq("half page down", move(g, at(0, 0), "half_page_down", view), at(3, 0));
eq("page down stops at the end", move(g, at(2, 0), "page_down", view), at(5, 0));
eq("} moves to the blank row", move(g, at(0, 0), "paragraph_forward", view), at(3, 0));
eq("{ moves to the top without a blank row", move(g, at(2, 0), "paragraph_backward", view), at(0, 0));
eq("% finds the closing brace", move(g, at(4, 10), "matching_bracket", view), at(4, 24));
eq("% finds the opening bracket", move(g, at(4, 20), "matching_bracket", view), at(4, 18));
eq("% looks right for a bracket", move(g, at(4, 0), "matching_bracket", view), at(4, 8));
eq("f finds a character", findChar(g, at(0, 0), "s", true, false), at(0, 6));
eq("t stops before it", findChar(g, at(0, 0), "s", true, true), at(0, 5));
eq("F finds it backward", findChar(g, at(0, 10), "g", false, false), at(0, 2));
eq("f fails off the line", findChar(g, at(0, 0), "Z", true, false), null);
eq("search forward", search(g, at(0, 0), "main", true), at(1, 7));
eq("search forward again", search(g, at(1, 7), "main", true), at(4, 3));
eq("search backward", search(g, at(4, 3), "main", false), at(1, 7));
eq("search with a capital is exact", search(g, at(0, 0), "Main", true), null);
eq("search with no match", search(g, at(0, 0), "zzz", true), null);
const wide = new Grid(() => ({ total: 1, rows: [{ cells: [{ text: "\u4e2d", wide: true }, { text: "a", wide: false }, { text: "b", wide: false }], wrapped: false }] }));
eq("search maps past a wide character", search(wide, at(0, 0), "ab", true), at(0, 2));

const key = (key, mods = {}, key_char) => keyToken({ key, key_char, modifiers: { shift: false, alt: false, control: false, platform: false, ...mods } });
eq("key: letter", key("w", {}, "w"), "w");
eq("key: shifted letter with its character", key("g", { shift: true }, "G"), "G");
eq("key: shifted letter without one", key("g", { shift: true }), "G");
eq("key: shifted digit without one", key("4", { shift: true }), "$");
eq("key: control chord", key("u", { control: true }), "ctrl-u");
eq("key: shifted arrow", key("left", { shift: true }), "shift-left");
eq("key: escape", key("escape"), "escape");
eq("key: enter with a newline character", key("enter", {}, "\n"), "enter");

function session(cursor = at(0, 0)) {
  const log = [];
  const mode = new CopyMode({
    grid: () => new Grid(read),
    view: () => view,
    select: (from, to, kind) => log.push(["select", from, to, kind]),
    copy: () => log.push(["copy"]),
    scroll: (lines) => log.push(["scroll", lines]),
  });
  mode.start(cursor);
  const press = (...tokens) => tokens.forEach((t) => mode.key(t));
  return { mode, log, press, last: () => log[log.length - 1] };
}
let s = session();
eq("copy mode starts with a one cell selection", s.last(), ["select", at(0, 0), at(0, 0), "cell"]);
s.press("w", "v", "e", "y");
eq("v e y copies one word", s.log.slice(-2), [["select", at(0, 2), at(0, 4), "cell"], ["copy"]]);
eq("yank leaves copy mode", s.mode.done, "yank");
s = session();
s.press("3", "j");
eq("a count repeats the motion", s.mode.cur, at(3, 0));
s.press("1", "0", "k");
eq("0 after a digit is part of the count", s.mode.cur, at(0, 0));
s.press("l", "l", "0");
eq("0 alone moves to the line start", s.mode.cur, at(0, 0));
s = session(at(1, 0));
s.press("V", "j");
eq("V selects whole rows", s.last(), ["select", at(1, 0), at(2, 0), "line"]);
s.press("o");
eq("o swaps the ends", [s.mode.anchor, s.mode.cur], [at(2, 0), at(1, 0)]);
s.press("V");
eq("V again ends the selection", s.mode.anchor, null);
s = session(at(1, 1));
s.press("D");
eq("D copies to the line end", s.log.slice(-2), [["select", at(1, 1), at(1, 13), "cell"], ["copy"]]);
s = session();
s.press("/", "m", "a", "i", "x", "backspace", "n", "enter");
eq("/ searches forward", s.mode.cur, at(1, 7));
s.press("n");
eq("n repeats the search", s.mode.cur, at(4, 3));
s.press("N");
eq("N searches the other way", s.mode.cur, at(1, 7));
s = session();
s.press("f", "s", ";");
eq("; repeats the character find", s.mode.cur, at(0, 11));
s.press(",");
eq(", repeats it the other way", s.mode.cur, at(0, 6));
s.press("shift");
s.press("2", "shift", "j");
eq("a bare modifier does not end a count", s.mode.cur, at(2, 6));
s = session();
s.press("shift-right", "shift-right");
eq("shift and an arrow extend a selection", s.last(), ["select", at(0, 0), at(0, 2), "cell"]);
s.press("ctrl-e");
eq("ctrl-e scrolls one row", s.last(), ["scroll", 1]);
s.press("q");
eq("q leaves copy mode", s.mode.done, "exit");
s = session();
s.press("enter");
eq("enter with nothing selected leaves", [s.mode.done, s.log.some((l) => l[0] === "copy")], ["exit", false]);
s = session();
s.press("?", "escape");
eq("escape in a search prompt keeps copy mode", [s.mode.done, s.mode.typing], [null, null]);

// go to directory and insert path
eq("plain path is not quoted", shellQuote("src/main.rs"), "src/main.rs");
eq("path with a space is quoted", shellQuote("notes (draft).md"), "'notes (draft).md'");
eq("quote inside a path", shellQuote("it's"), "'it'\\''s'");
eq("a leading = is quoted, zsh expands it", [shellQuote("=ls"), shellQuote("a=b")], ["'=ls'", "a=b"]);
// quotes do not hold against a terminal's editing keys: ctrl-u here would drop the cd and run the rest
eq("a path with control characters is never typed", ["a\x15touch x\n", "a\x03", "a\rb", "a\x1b[201~", "a\x7f", "a\x9b"].map(typable), [false, false, false, false, false, false]);
eq("other paths are", ["notes (draft).md", "it's", "caf\u00e9/\u{1F995}"].map(typable), [true, true, true]);
eq("absolute query", splitTyped("/usr/lo", "/home/u", "/w"), { dir: "/usr", rest: "lo" });
eq("home query", splitTyped("~/pro", "/home/u", "/w"), { dir: "/home/u", rest: "pro" });
eq("bare home", splitTyped("~", "/home/u", "/w"), { dir: "/home/u", rest: "" });
eq("parent query", splitTyped("../si", "/home/u", "/w/app"), { dir: "/w", rest: "si" });
eq("folder query ends in a slash", splitTyped("/usr/", "/home/u", "/w"), { dir: "/usr", rest: "" });
eq("a word is not a path", splitTyped("main", "/home/u", "/w"), null);
eq("home is unknown", splitTyped("~/x", "", "/w"), null);
eq("ls output", parseLs("src/\nREADME.md\n./\n"), [{ name: "src", dir: true }, { name: "README.md", dir: false }]);
eq("home shown as a tilde", tilde("/home/u/projects", "/home/u"), "~/projects");
const on = (home, ...paths) => paths.map((p) => tilde(p, home));
eq("only home and what is in it", on("/home/u", "/home/u", "/home/u/a/b", "/home/u2/a", "/home", "/home/u\\a", "/HOME/u/a"), ["~", "~/a/b", "/home/u2/a", "/home", "/home/u\\a", "/HOME/u/a"]);
eq("macos", on("/Users/u", "/Users/u/Library/x"), ["~/Library/x"]);
eq("windows", on("C:\\Users\\A Person", "C:\\Users\\A Person", "C:\\Users\\A Person\\dactyl", "C:\\Users\\A Person\\a\\b", "C:\\Users\\A Person2\\a", "D:\\work"),
  ["~", "~\\dactyl", "~\\a\\b", "C:\\Users\\A Person2\\a", "D:\\work"]);
eq("windows, as git and other programs write it", on("C:\\Users\\u", "C:/Users/u/dactyl", "c:\\users\\U\\dactyl"), ["~/dactyl", "~\\dactyl"]);
eq("a folder of a linux machine in a window on windows", on("C:\\Users\\u", "/home/u/a"), ["/home/u/a"]);
eq("no home or no folder", [tilde("/a", ""), tilde("C:\\a", ""), tilde(null, "/home/u"), tilde("", "C:\\Users\\u")], ["/a", "C:\\a", "", ""]);
eq("a folder's name", ["/home/u/dactyl", "/home/u/dactyl/", "/home/u/a\\b", "C:\\Users\\u\\dactyl", "C:/Users/u/dactyl", "\\\\server\\share\\a", "/", null].map(folderName), ["dactyl", "dactyl", "a\\b", "dactyl", "dactyl", "a", "", ""]);
const files = ["clients/linux/keys.json", "site/content/docs/keys.mdx", "docs/keybinds.md", "@types/node/index.d.ts"].map((p) => ({ id: p, title: p }));
eq("fuzzy match on a file name", order("keys.json", files, scoreEntry)[0].e.title, "clients/linux/keys.json");
eq("a query starting with @ is not a scope", order("@types", files, scoreEntry)[0]?.e.title, "@types/node/index.d.ts");
eq("empty query keeps the order", order("", files, scoreEntry).map((r) => r.e.title), files.map((f) => f.title));

// files
const keys = JSON.parse(text("keys.json"));
const { KEYED } = await import("../mods/dactyl-palette/catalog.js");
const palette = JSON.parse(text("mods/dactyl-topbar/mod.json")).palette.map((p) => p.command);
const bound = Object.values(keys.global).filter((a) => typeof a === "string" && a.startsWith("dactyl-topbar."));
eq("every top bar key has a palette entry", bound.filter((a) => !["dactyl-topbar.activity", "dactyl-topbar.layout"].includes(a) && !palette.includes(a) && !Object.values(KEYED).includes(a)), []);
const bar = [...text("mods/dactyl-topbar/main.js").matchAll(/if \(c === "(\w+)"\)/g)].map((m) => m[1]);
globalThis.H = new Proxy({ spaces: () => [], panes: () => [], terminals: () => [], agents: () => [], layoutOptions: () => ({}), exec: async () => ({ code: 1, stdout: "", stderr: "" }) }, { get: (t, k) => t[k] ?? (() => null) });
const load = fakeHost();
const { KeyCommands } = await load("dactyl-keys.js");
globalThis.window = { toggle_fullscreen() {} };
const handles = (command) => bar.includes(command) || new KeyCommands().run(command, { spawn() {}, notify() {} });
eq("a command nobody knows is not handled", handles("nonsense"), false);
eq("every top bar command is handled", [...new Set([...bound, ...palette])].filter((a) => !handles(a.split(".")[1])), []);

// ctrl-shift-w, as the window would run it
const host = {};
const world = (panes, focused, tabs = [["a", "b"], ["c"]], running = []) => {
  Object.assign(host, { ran: [], shared: {}, focused });
  const at = tabs.flatMap((ids, i) => ids.map((id) => ({ pane: id, tab: `tab${i}`, terminal: `t-${id}`, focused: focused?.pane === id })));
  host.panes = at.filter((p) => panes.includes(p.pane));
  host.spaces = tabs.length ? [{ id: "s", active: true, tabs: tabs.map((_t, i) => ({ id: `tab${i}`, active: i === 0 })) }] : [];
  host.terminals = at.map((p) => ({ address: p.terminal, state: "live", program: { shell: !running.includes(p.pane), name: "make" } }));
};
const others = globalThis.H;
globalThis.H = {
  run: (name, args) => host.ran.push([name, args]), focused: () => host.focused, panes: () => host.panes, spaces: () => host.spaces,
  terminals: () => host.terminals, shared: (k) => host.shared[k], setShared: (k, v) => { host.shared[k] = v; }, layoutOptions: () => host.options ?? {},
  notify: (n) => { host.said = n; }, machines: () => host.machines ?? [], exec: async (...a) => { host.execs.push(a[1].slice(2)); return { code: 0, stdout: "", stderr: "" }; },
  appHome: () => "/app", readTextFile: async (path) => host.files?.[path] ?? null, writeTextFile: async (path, text) => { (host.files ??= {})[path] = text; return null; },
};
const press = (command) => new KeyCommands().run(command, { spawn() {} });
world(["a", "b", "c"], { space: "s", tab: "tab0", pane: "a", terminal: "t-a" });
press("close");
eq("close takes the focused pane, not the tab", host.ran, [["pane.close", { pane: "a" }]]);
world(["a", "b", "c"], { space: "s", tab: "tab0", pane: "a", terminal: "t-a" }, undefined, ["a"]);
press("close");
eq("and asks first when something runs in it", [host.ran[0][1].name, host.shared["dactyl.confirm"].title, host.shared["dactyl.confirm"].args], ["dactyl-confirm", "Close pane?", { pane: "a" }]);
world(["a"], { space: "s", tab: "tab0", pane: "a", terminal: "t-a" }, [["a"]]);
press("close");
eq("a session's last pane takes the session along", host.ran, [["space.close", { id: "s", confirmed: true }]]);
world(["a", "b"], { space: "s", tab: "tab0", pane: null, terminal: null }, [["a", "b"], []]);
press("close");
eq("with no pane focused it is the tab", host.ran, [["tab.close", { id: "tab0", confirmed: true }]]);
world([], null, []);
press("close");
eq("with nothing open it is the window, which asks", [host.ran[0][1].name, host.shared["dactyl.confirm"].command], ["dactyl-confirm", "window.close"]);
const clock = Date.now;
const commands = new KeyCommands();
const times = (list) => {
  world(["a", "b", "c"], { space: "s", tab: "tab0", pane: "a", terminal: "t-a" });
  for (const at of list) {
    Date.now = () => 1000000 + at;
    commands.run("close", { spawn() {} });
  }
  Date.now = clock;
  return host.ran.length;
};
eq("a held key does not go on through the tabs", times([0, 500, 540, 580, 620, 730]), 2);
eq("two presses close two panes", times([5000, 5180]), 2);
world(["a", "b"], { space: "s", tab: "tab0", pane: "a", terminal: "t-a" });
press("close_tab");
eq("ctrl-alt-w still closes the tab", host.ran[0][0], "tab.close");

// reveal
const settle = () => new Promise((done) => setTimeout(done, 5));
const { reveal, settleReveals, barHidden, headersHidden } = await load("dactyl-reveal.js");
const saved = () => JSON.parse(host.files["/app/settings.json"]).layouts.dactyl;
await settle();
for (const [command, option, seen, chosen, shown] of [
  ["reveal_bar", "bar_hidden", "bar_revealed", true, false], ["reveal_headers", "pane_headers", "headers_revealed", "hidden", "always"],
]) {
  const start = { [option]: chosen, [seen]: false };
  Object.assign(host, { shared: {}, said: null, options: { ...start }, files: { "/app/settings.json": JSON.stringify({ layouts: { dactyl: start } }) } });
  const act = async (f) => { f(); await settle(); host.options = saved(); };
  await act(settleReveals);
  await act(() => press(command));
  await act(settleReveals);
  eq(`${command} shows what is hidden and leaves the choice`, saved(), { [option]: chosen, [seen]: true });
  eq("the part is drawn", [barHidden(), headersHidden()], [false, false]);
  await act(() => press(command));
  eq("the next press hides it again", saved(), start);
  await act(() => press(command));
  const { settleReveals: started } = await load(`dactyl-reveal.js?${command}`);
  await act(started);
  eq("a new start hides it again", saved(), start);
  await act(() => press(command));
  host.options = { ...saved(), [option]: shown };
  settleReveals();
  await settle();
  eq("choosing to show it ends the reveal", saved()[seen], false);
  eq("nothing was said", host.said, null);
  press(command);
  await settle();
  eq("with nothing hidden it says so and changes nothing", [Boolean(host.said.title), saved()[option]], [true, chosen]);
}

// refresh sessions
Object.assign(host, {
  execs: [], shared: {}, machines: [{ name: null, layout: "ready" }, { name: "box", layout: "unavailable" }],
  files: {
    "/rex/servers.json": JSON.stringify({ servers: [{ id: "1", name: "lost", want: true }, { id: "2", name: "fine", want: true }, { id: "3", name: "left", want: false }] }),
    "/rex/1.status.json": '{"state":"failed"}', "/rex/2.status.json": '{"state":"connected"}', "/rex/3.status.json": '{"state":"disconnected"}',
  },
});
globalThis.H.exec = async (_c, a) => { host.execs.push(a.slice(2)); return { code: 0, stdout: "/rex\n", stderr: "" }; };
press("refresh");
await settle();
eq("refresh connects again to a server that dropped, and to no other", host.execs.filter((a) => a[0] !== "state-dir"), [["reconnect", "1"]]);
eq("it reads the groups again", host.shared["dactyl.groups.rev"] > 0, true);
eq("and names what is not connected", host.said.body, "Not connected: box, lost");
globalThis.H = others;

eq("no key is bound twice across spellings", Object.keys(keys.global).length, new Set(Object.keys(keys.global).map((k) => k.toLowerCase())).size);

// the keys.json an install leaves in an app home
const source = fileURLToPath(here);
const installed = (before) => {
  const home = mkdtempSync(join(tmpdir(), "dactyl-keys-"));
  try {
    if (before) writeFileSync(join(home, "keys.json"), JSON.stringify(before));
    execFileSync("python3", ["-I", join(source, "setup/merge.py"), source, home], { stdio: "ignore" });
    return JSON.parse(readFileSync(join(home, "keys.json"), "utf8"));
  } finally {
    rmSync(home, { recursive: true, force: true });
  }
};
const defaults = ["ctrl-shift-n", "ctrl-shift-t", "ctrl-shift-w", "ctrl-shift-x", "ctrl-tab", "ctrl-shift-tab", "ctrl-pagedown", "ctrl-pageup", "ctrl-1", "ctrl-9", "ctrl-,", "ctrl-=", "ctrl--", "ctrl-0", "ctrl-shift-b", "ctrl-shift-o", "ctrl-shift-e", "ctrl-shift-z", "alt-h", "alt-left"];
const fresh = installed();
eq("a new home gets herdr-app's shortcuts", defaults.filter((k) => !fresh.global[k]), []);
eq("and its copy, paste and find", ["ctrl-shift-c", "ctrl-shift-v", "ctrl-shift-f"].filter((k) => !fresh.terminal[k]), []);
eq("dactyl's keys win over herdr-app's", [fresh.global["ctrl-shift-p"], fresh.global["ctrl-shift-k"]], [keys.global["ctrl-shift-p"], keys.global["ctrl-shift-k"]]);
const repaired = installed(keys);
eq("a home holding only dactyl's keys is repaired", defaults.filter((k) => !repaired.global[k]), []);
const edited = installed({ global: { "ctrl-shift-t": "tab.new", "ctrl-alt-9": "space.new" } });
eq("a home with its own shortcuts is left alone", [edited.global["ctrl-shift-w"], edited.global["ctrl-1"]], [undefined, undefined]);
const zoomKeys = ["ctrl-=", "ctrl-+", "ctrl--", "ctrl-0"];
eq("but still gets the zoom keys", zoomKeys.map((k) => edited.global[k]), ["app.zoom_in", "app.zoom_in", "app.zoom_out", "app.zoom_reset"]);
eq("without taking a zoom key the person bound", installed({ global: { "ctrl-shift-t": "tab.new", "ctrl-0": "tab.select:1" } }).global["ctrl-0"], "tab.select:1");
const withTopbar = readdirSync(new URL("layout", here)).filter((f) => text(`layout/${f}`).includes("dactyl-topbar")).map((f) => f.replace(".json", ""));
const closers = { "ctrl-shift-x": "dactyl-topbar.close_pane", "ctrl-shift-w": "dactyl-topbar.close", "ctrl-alt-w": "dactyl-topbar.close_tab", "shift-f2": "dactyl-topbar.rename_session", "shift-f10": "dactyl-topbar.session_menu", menu: "dactyl-topbar.session_menu", "ctrl-shift-s": "dactyl-topbar.layout", "ctrl-shift-b": "dactyl-topbar.layout" };
eq("close and sidebar keys go through the top bar in dactyl layouts", withTopbar.filter((n) => JSON.stringify(keys[`layout:${n}`]) !== JSON.stringify(closers)), []);
eq("and stay herdr-app's own elsewhere", [fresh.global["ctrl-shift-x"], fresh.global["ctrl-shift-w"]], ["pane.close", "tab.close"]);

finish();
