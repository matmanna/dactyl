// run: node clients/linux/tools/test-session-folder.mjs
// the path beside a session's name follows the folder the name follows: that of its first terminal
import { readFileSync } from "node:fs";
import { eq, check, finish, fakeHost } from "./harness.mjs";

const tree = JSON.parse(readFileSync(new URL("../layout/dactyl.json", import.meta.url), "utf8"));
const space = (id, name, more = {}) => ({ id, name, named: false, folder: "/home/me/a", tabs: [{ id: `${id}-1` }, { id: `${id}-2` }], ...more });
const pane = (tab, cwd, more = {}) => ({ pane: `${tab}-${cwd}`, tab, terminal: `${tab}-${cwd}`, cwd, program: {}, ...more });
const state = { spaces: [], panes: [] };
const app = { shared: {} };
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces: () => state.spaces, panes: () => state.panes, terminals: () => [], focused: () => null, layout: () => tree,
  settings: () => ({}), shared: (k) => app.shared[k] ?? null, setShared: (k, v) => { app.shared[k] = v; }, checking: () => false, appHome: () => "/app", home: () => "/home/me",
  props: () => ({}), theme: () => ({}), run: () => {}, openOverlay: () => "o", closeOverlay() {}, notify() {}, readTextFile: async () => null, writeTextFile: async () => {},
  exec: async () => ({ code: 1, stdout: "", stderr: "" }), layoutOptions: () => ({ reduce_motion: "on", bar_tabs: "always" }), keys: () => [], layouts: () => [], commands: () => [], telemetry: () => null, themes: () => [], agents: () => [], machines: () => [],
  window: () => ({ visible: true, active: true, platform: "linux" }), updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};

const load = fakeHost({ "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });
const { folderNow } = await load("dactyl-bar.js");
const at = (s, panes) => folderNow(s, Map.groupBy(panes, (p) => p.tab));
const s = space("s", "b");
eq("where the first terminal is, not where it started", at(s, [pane("s-1", "/home/me/b")]), "/home/me/b");
eq("the first tab wins over the others, whichever is listed first", at(s, [pane("s-2", "/home/me/c"), pane("s-1", "/home/me/b")]), "/home/me/b");
eq("the first of two splits", at(s, [pane("s-1", "/home/me/b"), pane("s-1", "/home/me/c")]), "/home/me/b");
eq("a pane without a terminal is passed over", at(s, [pane("s-1", null, { terminal: null }), pane("s-2", "/home/me/c")]), "/home/me/c");
eq("a folder not known yet: the one it started in", at(s, [pane("s-1", null)]), "/home/me/a");
eq("no panes yet", at(s, []), "/home/me/a");
const far = space("box/s", "b", { machine: "box", tabs: [{ id: "box/t" }] });
eq("another machine", at(far, [pane("box/t", "/srv/b")]), "/srv/b");
const rx = space("rx01234567-1", "api", { folder: "/srv/api", tabs: [{ id: "r" }] });
eq("a rex server: the folder it reports", at(rx, [pane("r", "/box:/srv/web")]), "/box:/srv/web");
eq("and not the stand-in's own before that", at(rx, [pane("r", "/")]), "/srv/api");

state.spaces = [space("s", "my own name", { named: true }), space("n", "b", { index: 1 })];
state.panes = [pane("s-1", "/home/me/moved"), pane("s-2", "/home/me/other"), pane("n-1", "/home/me/b")];
const cx = { bind_keys() {}, new: (View, props) => ({ View, props }), focus_handle: () => ({ focus() {} }), notify() {}, spawn() {}, sleep: async () => {}, timer: { after() {}, every() {} }, stop_propagation() {} };
const words = (node) => (typeof node === "string" ? [node] : node?.calls ? node.kids.flatMap(words) : []);
const { default: Sidebar } = await load("sidebar.js");
const side = new Sidebar();
side.init({}, cx);
let shown = words(side.render(cx));
check("the row keeps the person's name", shown.includes("my own name"), shown);
check("its path is where it is now", shown.includes("~/moved") && shown.includes("~/b") && !shown.includes("~/a"), shown);
side.filtering = true;
side.filter.set_value("moved");
shown = words(side.render(cx));
check("the filter finds it by that path", shown.includes("my own name") && !shown.includes("~/b"), shown);
side.filter.set_value("/me/a");
check("and not by the one it left", !words(side.render(cx)).includes("my own name"));
finish();
