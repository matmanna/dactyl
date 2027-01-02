// run: node clients/linux/tools/test-plugins.mjs
// plugins in the Blocks section and the palette, with stand-ins for herdr-app, the real dactyl command and a local repository
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync, existsSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, delimiter } from "node:path";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const rex = new URL("../../../compat/rex-cli/rex", import.meta.url).pathname;
const python = execFileSync("python3", ["-c", "import sys; print(sys.executable)"], { encoding: "utf8" }).trim();
const dir = mkdtempSync(join(tmpdir(), "settings-plugins-"));
process.on("exit", () => rmSync(dir, { recursive: true, force: true }));
const env = {
  HOME: dir, XDG_CONFIG_HOME: join(dir, "config"), XDG_DATA_HOME: join(dir, "data"), XDG_STATE_HOME: dir, XDG_RUNTIME_DIR: join(dir, "run"),
  PATH: process.env.PATH, DACTYL_PLUGIN_TEST_FILE_URLS: "1", GIT_CONFIG_NOSYSTEM: "1", GIT_CONFIG_GLOBAL: "/dev/null",
};
mkdirSync(env.XDG_RUNTIME_DIR, { mode: 0o700 });
// a PATH that has git and no lua, and the checks that need a plugin to load
const bare = join(dir, "bare");
mkdirSync(bare);
symlinkSync(execFileSync("sh", ["-c", "command -v git"], { encoding: "utf8" }).trim(), join(bare, "git"));
const lua = env.PATH.split(delimiter).some((p) => ["luajit", "lua5.1", "lua51", "lua"].some((n) => existsSync(join(p, n))));
const skip = (name) => console.log(`skip ${name}: no Lua on this computer`);
const loads = lua ? { check, eq } : { check: skip, eq: skip };
const put = (path, text) => { mkdirSync(dirname(join(dir, path)), { recursive: true }); writeFileSync(join(dir, path), text); };
const repo = join(dir, "repos/me/rex-clock");
const git = (...args) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args], { cwd: repo, env, encoding: "utf8" }).trim();
const commit = (files) => {
  for (const [path, text] of Object.entries(files)) put(`repos/me/rex-clock/${path}`, text);
  git("add", "-A");
  git("commit", "-q", "-m", "x");
  return git("rev-parse", "HEAD");
};
mkdirSync(repo, { recursive: true });
git("init", "-q", "-b", "main");
const clockLua = (title) => `return { setup = function(o)
  rex.action{ name = "clock", title = "${title}", run = function() end }
  rex.block_type{ name = "me.clock", title = "Clock face", draw = function() return rex.tui.text("tick") end }
  rex.bind("ctrl+shift+k", "clock")
end }\n`;
const first = commit({ "lua/clock.lua": clockLua("Show the time"), "README.md": "# rex-clock\n\nShows the time in a small pane.\n" });
const link = `file://${repo}`;

const world = { shared: {}, toasts: [], opened: [], props: { section: "blocks" } };
const colors = Object.fromEntries("background foreground muted dim border accent selected hover popover chrome needs blocked failed".split(" ").map((k) => [k, "#808080ff"]));
const host = {
  exec: async (command, args) => {
    if (!args.includes("plugin") && !args.includes("block")) return { code: 1, stdout: "", stderr: "" };
    const r = spawnSync(python, ["-B", rex, ...args], { env, encoding: "utf8" });
    return { code: r.status, stdout: r.stdout, stderr: r.stderr };
  },
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; }, notify: (n) => world.toasts.push(n),
  theme: () => colors, themes: () => [], layouts: () => [], layout: () => null, layoutOptions: () => ({}), settings: () => ({}), fonts: () => [],
  machines: () => [], spaces: () => [], updates: () => null, checking: () => false, readTextFile: async () => null, appHome: () => "/a", home: () => "/h", props: () => world.props,
};
globalThis.H = new Proxy(host, { get: (t, k) => t[k] ?? (() => undefined) });

const mod = "mods/dactyl-settings/";
const load = fakeHost(Object.fromEntries(["main.js", "model.js", "system.js", "keys-model.js", "keys-names.js", "keys-presets.js", "keys-panel.js", "rows-behavior.js", "rows-blocks.js", "rows-bring.js", "rows-plugins.js", "rows-system.js", "rows-terminal.js"].map((f) => [f, mod + f])));
const { default: Settings } = await load("main.js");
const { loadPluginRows } = await load("rows-plugins.js");
const { loadPlugins } = await load("dactyl-plugins.js");

const jobs = [];
const cx = { notify() {}, stop_propagation() {}, open_url: (u) => world.opened.push(u), focus_handle: () => ({ focus() {}, is_focused: () => true }), timer: { after() {}, every() {} }, spawn: (fn) => { const j = fn(cx); jobs.push(j); return j; }, sleep: (ms) => (ms === 1000 ? Promise.resolve() : new Promise(() => {})), bind_keys() {} };
const words = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(words));
const settle = async () => { while (jobs.length) await Promise.all(jobs.splice(0)); };
const make = () => {
  const view = new Settings();
  host.checking = () => true;
  view.init({}, cx);
  host.checking = () => false;
  return view;
};

const view = make();
const has = (text) => words(view.render(cx)).some((w) => w.includes(text));
const row = (title) => view.shown().find((r) => r.title === title);
check("nothing is shown before the list is read", !view.sections().some(([id]) => id === "blocks"));
await loadPlugins();
check("the section is there with no blocks and no plugins", view.sections().some(([id]) => id === "blocks"));
eq("an empty list has a way to add, more to find, and the tried ones", view.shown().slice(0, 3).map((r) => [r.head, r.title, r.type]), [["Plugins", "Add plugin", "pick"], [undefined, "More plugins", "button"], ["Tried in Dactyl", world.shared["dactyl.plugins"].tried[0].name, "button"]]);
eq("more plugins says whose list it is", row("More plugins").note, "A list kept by people who use Rex");
check("the tried group says what was done and when", has(`Written for Rex by other people. Each one's main action worked here on ${world.shared["dactyl.plugins"].tried_on}. Not a security review.`));
view.act(cx, row("More plugins"));
check("more plugins opens a page", world.opened.at(-1)?.startsWith("https://github.com/"), world.opened);

const type = async (text) => {
  view.act(cx, row("Add plugin"));
  view.query = text;
  view.act(cx, view.shown()[0]);
  const during = row("Add plugin").note;
  await settle();
  return during;
};
check("a fetch says so on its row", (await type("http://example.com/me/x")).startsWith("Fetching"));
eq("a link that cannot be used is said on the row", [view.block, row("Add plugin").note, row("Add plugin").bad], [null, "Use an https link, or owner/repo", true]);

// this page is read without running lua, so naming one is enough to see it as it is where there is one
if (!lua) env.DACTYL_LUA_BIN = join(dir, "no-lua");
const scrolls = [];
view.scroller.scroll_to_item = (i) => scrolls.push(i);
await type(link);
check("the page before adding names the plugin", view.block?.title === "Add me/rex-clock?" && has("Shows the time in a small pane."), view.block);
const sheet = () => Object.fromEntries(view.shown().map((r) => [r.title, r.note ?? r.label]));
eq("it says the commit, the commands, the blocks and the keys", [Object.values(sheet())[0], sheet().Commands, sheet().Blocks, sheet()["Keys it asks for"]],
  [`Commit ${first.slice(0, 7)}`, "Show the time", "Clock face", "ctrl+shift+k"]);
check("and that a plugin can run programs", has("Runs with your full access. Dactyl does not limit it") && has("Add and turn on") && has("Cancel"));
const untried = (commits) => {
  const { sheet } = view.block, { found } = sheet;
  const said = commits.map((tried) => { sheet.found = { ...found, tried }; return has("Newer than the commit tried in Dactyl"); });
  sheet.found = found;
  return said;
};
eq("a commit past the tried one says so before it is added", untried(["0".repeat(40), first, null]), [true, false, false]);
eq("the add button is chosen", view.shown()[view.sel].label, "Add and turn on");
const byId = (node, id) => (node?.calls?.some(([n, v]) => n === "id" && v === id) ? node : (node?.kids ?? []).map((k) => byId(k, id)).find(Boolean));
const drawn = view.render(cx);
eq("it opens at its first row", [scrolls.slice(-1), view.shown()[0].title.endsWith("me/rex-clock")], [[0], true]);
check("the bar and its buttons are below the list, not in it", words(byId(drawn, "set-foot")).join() === "Runs with your full access. Dactyl does not limit it,Cancel,Add and turn on"
  && !words(byId(drawn, "set-list-block")).includes("Runs with your full access. Dactyl does not limit it"), words(byId(drawn, "set-foot")));
const press = (key) => { view.key({ key }, cx); return view.shown()[view.sel].id; };
eq("down goes from the bar to the first row and up goes back", [press("down"), press("up"), press("up")], ["sheet-from", "sheet-go", "sheet-keys"]);
view.query = "zebra";
view.sel = 0;
const asks = jobs.length;
view.enter(cx);
check("enter in the search box never presses the bar", view.block && jobs.length === asks && has("Cancel"));
view.query = "";
const realNow = Date.now;
let now = realNow();
Date.now = () => now;
const enter = (after, more) => { now += after; view.key({ key: "enter", ...more }, cx); return [Boolean(view.block), jobs.length]; };
const reopen = async () => { await type(link); view.render(cx); };
view.back(cx);
await reopen();
eq("enter held from the link field does not add", [enter(30, { is_held: true }), enter(1500, { is_held: true }), ...Array.from({ length: 60 }, () => enter(30))].filter(([open, n]) => !open || n), []);
eq("nor does a second press soon after it", enter(400), [true, 0]);
let went = 0;
view.block.sheet.go = () => went++;
eq("a fresh enter after the delay does", [enter(1000)[0], went], [false, 1]);
await reopen();
view.block.sheet.go = () => went++;
byId(view.render(cx), "set-sheet-go").calls.find(([n]) => n === "on_click")[1]({}, cx);
eq("a click does at once", [view.block, went], [null, 2]);
Date.now = realNow;
await reopen();
check("nothing is kept while it asks", !existsSync(join(dir, "data/dactyl/plugins")));
view.shown().at(-1).aside.press(cx);
eq("cancel goes back and adds nothing", [view.block, world.shared["dactyl.plugins"].plugins.length, existsSync(join(dir, "data/dactyl/plugins"))], [null, 0, false]);

await type(link);
const second = commit({ "lua/clock.lua": clockLua("Show the hour") });
view.act(cx, view.shown()[view.sel]);
await settle();
const clock = () => row("me/rex-clock");
delete env.DACTYL_LUA_BIN;
loads.eq("adding turns it on, at the commit that was shown", [clock()?.value, clock()?.note], [true, "Shows the time in a small pane.\nSearch Show the time in the palette"]);
loads.eq("a notice names what it added", world.toasts.at(-1), { title: "me/rex-clock is on", body: "Commands: Show the time. Blocks: Clock face. Keys it asks for: ctrl+shift+k", level: "success" });
check("the row draws with its switch and details", has("me/rex-clock") && has("Details"));
loads.check("its block is not listed twice", !row("Clock face") && world.shared["dactyl.blocks"].some((b) => b.managed === "me/rex-clock"), world.shared["dactyl.blocks"]);

clock().set(cx, false);
await settle();
eq("the switch turns it off", clock().value, false);
clock().set(cx, true);
await settle();
loads.eq("and on", clock().value, true);

view.act(cx, clock());
loads.eq("its page", view.shown().map((r) => r.title), ["On", `Commit ${first.slice(0, 7)}`, "Commands", "Blocks", "Keys", "Options", "Delete its files and options"]);
world.shared["dactyl.plugins"].plugins[0].actions = [];
view.sel = view.shown().findIndex((r) => r.title === "Options");
await settle();
loads.eq("what its files say fills in what the list lacks, and the chosen row stays", [row("Commands").note, view.shown()[view.sel].title], ["Show the time", "Options"]);
view.act(cx, row("Options"));
view.query = "[1]";
view.act(cx, view.shown()[0]);
await settle();
check("wrong options are refused on their row", row("Options").bad && row("Options").note.includes("json object"), row("Options"));
view.act(cx, row("Options"));
view.query = '{"a": 1}';
view.act(cx, view.shown()[0]);
await settle();
eq("options are kept", [row("Options").shown, row("Options").note, row("Options").bad], ["Set", '{"a":1}', false]);

view.act(cx, row(`Commit ${first.slice(0, 7)}`));
await settle();
eq("a newer version is shown before it is used", [view.block?.title, view.shown()[0].note, view.shown().at(-1).label], ["Update me/rex-clock?", `Commit ${first.slice(0, 7)} -> ${second.slice(0, 7)}`, "Update"]);
eq("an update past the tried commit says so", untried([first, second, null]), [true, false, false]);
view.act(cx, view.shown().at(-1));
await settle();
eq("then it is updated", world.shared["dactyl.plugins"].plugins[0].commit, second);
check("no row of the list has a commit", view.shown().every((r) => !/Commit/.test(r.note ?? "")));
view.act(cx, clock());
view.act(cx, row(`Commit ${second.slice(0, 7)}`));
await settle();
eq("with nothing newer it says so", row(`Commit ${second.slice(0, 7)}`).note, "Up to date");
view.back(cx);

put("data/dactyl/plugins/me/rex-clock/lua/clock.lua", "error('broken here')");
await loadPlugins();
loads.eq("a plugin that does not load says so in its row", [clock().bad, clock().note], [true, "It did not load"]);
view.act(cx, clock());
loads.check("and its page has the error", row("It did not load")?.bad && row("It did not load").note.includes("broken here"), view.shown());
view.back(cx);

put("data/rex/lazy/other/lua/other.lua", "");
put("data/rex/lazy/other/.git/config", '[remote "origin"]\n\turl = https://github.com/me/other.git\n');
put("data/rex/lazy/other/.git/HEAD", `${"a".repeat(40)}\n`);
await loadPlugins();
eq("plugins of a rex setup are listed apart, with a way to import", view.shown().filter((r) => r.id.startsWith("rex-")).map((r) => [r.head, r.title, r.type, r.label, r.note]),
  [["From your Rex setup", "me/other", "button", "Import", "Kept by lazy.rex, not loaded here"]]);

world.shared["dactyl.plugins"] = { ...world.shared["dactyl.plugins"], tried: [
  { name: "me/notes", about: "Keep notes", note: "Only its list was tried", source: link, commit: first, readme: "https://github.com/me/notes#readme", programs: [{ name: "git", installed: true }, { name: "wt", installed: false }] },
] };
const notes = row("me/notes");
eq("a tried one says what it does and what it needs", [notes.head, notes.note, notes.label, notes.aside.label], ["Tried in Dactyl", "Keep notes\nOnly its list was tried\nNeeds wt, which is not installed", "Add", "Open readme"]);
notes.aside.press(cx);
eq("its readme is beside that", world.opened.at(-1), "https://github.com/me/notes#readme");
eq("the groups are in order", view.shown().map((r) => r.head).filter(Boolean).slice(-3), ["Plugins", "Tried in Dactyl", "From your Rex setup"]);
view.act(cx, row("me/notes"));
await settle();
eq("add asks first, at the tried commit", [view.block?.title, view.shown()[0].note], ["Add me/rex-clock?", `Commit ${first.slice(0, 7)}`]);
view.back(cx);

const { problems, adds, usage, sentence } = await load("dactyl-plugins.js");
const found = { mac_only: ["osascript"], needs: "No Lua", build: ["Makefile"], programs: [{ name: "sh", installed: true }, { name: "wt", installed: false }, { name: "jq", installed: false, unnamed: true }],
  actions: [{ name: "pick", title: "Trees: Pick one" }], blocks: [{ flavor: "me.trees", title: "Trees" }], missing: [{ call: "rex.a", actions: ["pick"] }, { call: "rex.b", actions: ["pick"], blocks: ["me.trees"] }] };
eq("what stops a plugin, the worst first", problems(found).map((r) => [r.title, r.note]), [["No Lua", "It cannot load until one is installed"], ["Made for macOS only", "Uses osascript"],
  ["May not work: Trees: Pick one, Trees", "Uses a Rex feature Dactyl does not have"], ["Needs wt and jq, which are not installed", undefined], ["May need to be built first", "Has Makefile. Add it with dactyl plugin add in a terminal to give the command its readme names"]]);
eq("a missing call nothing is known of", problems({ missing: [{ call: "rex.d", actions: [] }] }).map((r) => r.title), ["Parts of it may not work"]);
eq("one beside a known one", problems({ ...found, needs: null, mac_only: [], build: [], programs: [], missing: [...found.missing, { call: "rex.d" }] }).map((r) => r.title), ["May not work: Trees: Pick one, Trees, and other parts"]);
eq("programs are the ones its source names", adds(found).at(-1), { id: "programs", title: "Programs named in its source", note: "sh, wt. It may run others" });
eq("with nothing lacking there is no row about it", problems({ actions: [{ title: "Go" }], programs: [{ name: "git", installed: true }], missing: [], partial: ["rex.bind"] }), []);
const trees = [{ title: "Trees: Pick one" }, { title: "Trees: Plan..." }];
eq("how to use one: a key, the palette, a block", [usage({ actions: trees }, "ctrl+k"), usage({ actions: trees }), usage({ actions: [{ title: "Go..." }] }), usage({ actions: [], blocks: [{ title: "Tree list" }] }), usage({ keys: [] }, "ctrl+k")],
  ["ctrl+k, or search Trees in the palette", "Search Trees in the palette", "Search Go in the palette", "Open Tree list from the block list", "ctrl+k"]);
eq("a reason reads as a sentence, and a name keeps its spelling", ["no plugin found in me/x. if it is one, y", "me/x is there", "clock.lua:1: x"].map(sentence), ["No plugin found in me/x. If it is one, y", "me/x is there", "clock.lua:1: x"]);

// the keys: what the window gave, and what something else has
const bind = (keys, id) => ({ id, keys, action: "clock", title: "Show the time", managed: "me/rex-clock", command: `dactyl-topbar.rex_key-${id}` });
const mine = { name: "me/rex-clock", source: "https://github.com/me/rex-clock", commit: first, enabled: true, options: {}, actions: [{ name: "clock", title: "Show the time" }], blocks: [], keys: [{ key: "ctrl+shift+k" }, { key: "ctrl+shift+j" }] };
const kept = world.shared["dactyl.plugins"];
world.shared["dactyl.plugins"] = { ...kept, plugins: [mine] };
world.shared["dactyl.rex.actions"] = { actions: [], modes: [], bindings: [bind("ctrl-shift-k", "a"), bind("ctrl-shift-j", "b")] };
view.keys.defaults = {};
view.keys.file = { global: { "ctrl-shift-k": "tab.new", "ctrl-shift-j": "dactyl-topbar.rex_key-b" } };
eq("only a key that works is named", clock().note, "ctrl+shift+j, or search Show the time in the palette");
view.act(cx, clock());
eq("the page says what has the other", [row("Keys").note, row("Keys").label], ["ctrl+shift+j\nctrl+shift+k is already used by New tab", "Change"]);
row("Keys").press(cx);
eq("and its button opens the keyboard section", view.section, "keyboard");
view.go(cx, "blocks");
view.keys.file = { global: { "ctrl-shift-k": "tab.new", "ctrl-shift-j": "tab.new" } };
eq("with none it is the palette", clock().note, "Search Show the time in the palette");
world.shared["dactyl.plugins"] = { ...kept, plugins: [{ ...mine, enabled: false }] };
view.act(cx, clock());
eq("one that is off only asks", row("Keys it asks for").note, "ctrl+shift+k, ctrl+shift+j");
view.back(cx);
world.shared["dactyl.plugins"] = kept;

const plugins_json = "config/dactyl/plugins.json";
const whole = readFileSync(join(dir, plugins_json), "utf8");
put(plugins_json, "{");
delete world.shared["dactyl.plugins"];
await loadPlugins();
eq("a list that cannot be read has a row to try again", [row("Could not read the plugin list")?.head, row("Could not read the plugin list")?.label, view.sections().some(([id]) => id === "blocks")], ["Plugins", "Try again", true]);
put(plugins_json, whole);
view.act(cx, row("Could not read the plugin list"));
await settle();
eq("and that brings it back", [Boolean(row("Could not read the plugin list")), Boolean(clock())], [false, true]);

const bareRepo = join(dir, "repos/me/plain");
mkdirSync(bareRepo, { recursive: true });
writeFileSync(join(bareRepo, "README.md"), "# plain\n");
for (const args of [["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "x"]]) execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args], { cwd: bareRepo, env });
await type(`file://${bareRepo}`);
eq("a link that is no plugin", row("Add plugin").note, "No plugin found in me/plain. If it has its own installer, follow its readme");
view.plugError = null;

world.props = { section: "blocks", plugin: "me/rex-clock", press: "remove" };
const asked = make();
loadPluginRows(asked, cx, world.props);
await settle();
eq("the palette's remove asks first", [asked.pick?.row.title, asked.shown().map((r) => r.title)], ["Remove me/rex-clock?", ["Cancel", "Remove"]]);
asked.act(cx, asked.shown()[1]);
await settle();
check("and removes it", !world.shared["dactyl.plugins"].plugins.length && !existsSync(join(dir, "data/dactyl/plugins")) && !existsSync(join(dir, "config/dactyl/plugins.json")), world.shared["dactyl.plugins"].plugins);
eq("back on the list", asked.block, null);
const adding = make();
loadPluginRows(adding, cx, { section: "blocks", plugin: "add" });
await settle();
eq("the palette's add opens the field", adding.pick?.row.title, "Add plugin");

const NEEDS = "Plugins need LuaJIT or Lua 5.1, and neither is installed";
const PATH = env.PATH;
env.PATH = bare;
await type(link);
eq("with no lua the page says so first, and what adding does", [view.shown()[0].title, view.shown().at(-1).label], [NEEDS, "Add, switched off"]);
const before = world.toasts.length;
view.act(cx, view.shown().at(-1));
await settle();
const off = () => { const r = row("me/rex-clock"); return [r?.value, r?.note, r?.bad]; };
eq("it is added and off, and its row says why", [...off(), world.toasts.length - before], [false, NEEDS, true, 0]);
eq("the list says it once, above the plugins", view.shown().filter((r) => r.title === NEEDS).map((r) => r.head), ["Plugins"]);
row("me/rex-clock").set(cx, true);
await settle();
eq("turning it on says the same and leaves it off", off(), [false, NEEDS, true]);
env.PATH = PATH;
if (lua) {
  await loadPlugins();
  view.plugError = null;
  eq("once lua is there the row no longer says so", off(), [false, "Shows the time in a small pane.", false]);
}

finish();
