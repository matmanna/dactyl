// run: node clients/linux/tools/test-agents-list.mjs
// the agents list under the sessions, and idle agents in the activity list
import { eq, finish, fakeHost } from "./harness.mjs";

const app = { shared: {}, settings: {}, ran: [], options: {}, agents: [], panes: [], reports: [] };
const spaces = () => [{ id: "s", name: "shop", folder: "/w", active: true, tabs: [
  { id: "a", name: "checkout", named: true, active: true }, { id: "b", name: "2", named: false }] }];
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces, agents: () => app.agents, panes: () => app.panes, terminals: () => app.reports,
  focused: () => null, layout: () => (app.side ? { id: "root", children: [{ id: "sidebar", hidden: app.side.hidden, size: { px: 272 } }] } : null), settings: () => ({ zoom: app.zoom }), shared: (k) => app.shared[k] ?? null, setShared: (k, v) => { app.shared[k] = v; },
  checking: () => false, appHome: () => "/app", home: () => "/home/me", props: () => ({}), theme: () => ({ needs: "needs-colour" }), run: (...a) => app.ran.push(a),
  openOverlay: () => "o1", closeOverlay() {}, notify() {}, readTextFile: async () => JSON.stringify(app.settings), writeTextFile: async (_p, text) => { app.settings = JSON.parse(text); },
  exec: async () => ({ code: 0, stdout: "", stderr: "" }), layoutOptions: () => ({ reduce_motion: "on", ...app.options }), keys: () => [], layouts: () => [],
  commands: () => [], telemetry: () => null, themes: () => [], machines: () => [], window: () => ({ visible: true, active: true, platform: "linux" }),
  updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};
const load = fakeHost({ "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });
const { agentRows, agentsList, agentsMenu, rowLimit, mostHeight, AgentsSize, toggleInSidebar, listSwapped, CLOSED, HEIGHT } = await load("dactyl-agents-list.js");
const size = new AgentsSize();

let n = 0;
const agent = (status, report, more = {}) => {
  const address = `t${++n}`;
  if (report) app.reports.push({ address, report });
  return { address, pane: `p${n}`, tab: "a", space: "s", space_name: "shop", status, since: n, focused: false, program: { name: "Claude Code" }, ...more };
};
const pane = (terminal, program, status = null) => ({ pane: `x${terminal}`, terminal, tab: "b", status, name: null, focused: false, program });
const claude = (status, report, more) => agent(status, report, more);

const idle = claude("idle");
const working = claude("working", { state: "working", msg: "running tests" });
const done = claude("done");
const blocked = claude("blocked", { state: "blocked", kind: "permission" });
const failed = claude("idle", { state: "error", msg: "rate limit" });
app.agents = [idle, working, done, blocked, failed];
app.panes = [pane("codex", { name: "Codex", key: "codex", agent: false }), pane("sh", { name: "zsh", agent: false })];
const rows = agentRows(app.agents, app.panes, spaces());
eq("most urgent first, then working, idle and not known", rows.map((r) => r.state), ["blocked", "failed", "done", "working", "idle", "unknown"]);
eq("what each wants", rows.map((r) => r.want), ["needs permission", "rate limit", "done", "running tests", "idle", "no status"]);
const nested = (command) => agentRows([claude("blocked", { state: "blocked", kind: "question", app: "omp", msg: `Console: ${command}` })], [], spaces()).map((r) => [r.state, r.want]);
eq("a command that waits for input, and an agent run by omp", [nested("sudo apt upgrade"), nested("omp --goal x")],
  [[["blocked", "Command waits for input: sudo apt upgrade"]], [["working", "In a console: omp --goal x"]]]);
eq("a plain terminal is not listed", rows.some((r) => r.address === "sh"), false);

const draw = () => { app.panes = app.panes.slice(); return agentsList({}, size); };
const all = (node) => (node?.calls ? [node, ...node.kids.flatMap(all)] : []);
const calls = (node, name) => node.calls.filter(([x]) => x === name).map((c) => c[1]);
const ids = (node) => all(node).map((x) => calls(x, "id")[0]).filter(Boolean);
const find = (node, id) => all(node).find((x) => calls(x, "id")[0] === id);

app.agents = [];
eq("no agent reports: no section, though one says nothing", draw(), null);
app.agents = [idle];
eq("only idle agents are still listed", [...draw().listed], [idle.address, "codex"]);
app.options = { activity_view: "replace" };
eq("in place of the sessions: nothing below them", draw(), null);
app.options = {};

app.agents = [...Array.from({ length: 20 }, () => claude("idle")), blocked];
app.panes = [];
const many = draw();
eq("twenty idle agents do not push the urgent one away", [ids(many.el)[3], ids(many.el).length, many.listed.size], [`agents-${blocked.address}`, 11, 7]);
app.ran = [];
find(many.el, `agents-${blocked.address}`).calls.find(([x]) => x === "on_click")[1]();
eq("a click goes to the agent", app.ran, [["agent.focus", { terminal: blocked.address }]]);
eq("and the rest are a press away", all(find(many.el, "agents-more")).flatMap((x) => x.kids).filter((k) => typeof k === "string"), ["14 more"]);
eq("rows fit the height", [rowLimit(900), rowLimit(500), rowLimit(300)], [8, 6, 3]);
app.shared[CLOSED] = true;
eq("closed, nothing is said in it", [draw().listed.size, draw().open], [0, false]);
find(draw().el, "agents-head").calls.find(([x]) => x === "on_click")[1]({}, { notify() {} });
eq("its heading opens it", app.shared[CLOSED], false);

// the drag on the line above them
const at = (y, more = {}) => ({ position: { x: 100, y }, pressed_button: "left", click_count: 1, ...more });
const on = (name) => find(draw().el, "agents-size").calls.filter(([x]) => x === name).at(-1);
const press = (y, more) => on("on_mouse_down")[2](at(y, more), cx0);
const moveTo = (y, more) => on("on_window_mouse_move")[1](at(y, more), cx0);
const release = () => on("on_window_mouse_up")[2]({}, cx0);
const cx0 = { notify() {}, stop_propagation() { app.stopped = true; } };
const list = () => all(draw().el).find((x) => calls(x, "id")[0] === "agents-list");
press(600);
release();
eq("a press without a move chooses no height", [app.shared[HEIGHT] ?? null, app.stopped], [null, true]);
press(600);
moveTo(500);
release();
eq("dragging up makes it taller than it was", app.shared[HEIGHT], 8 * 24 + 100);
eq("and then every agent is in it, to scroll", [calls(list(), "h")[0], list().kids.flat().length, Boolean(find(draw().el, "agents-more"))], [292, 21, false]);
eq("the sessions keep their part: a drag stops there", (press(600), moveTo(-900), release(), app.shared[HEIGHT]), mostHeight(900));
globalThis.window = { viewport_size: () => ({ width: 1400, height: 500 }) };
eq("a lower window shows less and forgets nothing", [calls(list(), "h")[0], app.shared[HEIGHT]], [mostHeight(500), mostHeight(900)]);
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
eq("and a taller one has it back", calls(list(), "h")[0], 620);
press(280);
moveTo(280 + 620 - 96);
release();
eq("dragging down makes it smaller", app.shared[HEIGHT], 96);
app.agents = [blocked];
eq("with few agents the line stays where it was put", calls(list(), "h")[0], 96);
press(600);
moveTo(900);
release();
eq("dragged far down it closes to its heading and keeps the height", [app.shared[CLOSED], app.shared[HEIGHT], Boolean(list())], [true, 96, false]);
press(600);
moveTo(520);
release();
eq("and dragging up opens it", [app.shared[CLOSED], app.shared[HEIGHT]], [false, 80]);
press(600, { click_count: 2 });
eq("a double click goes back to the automatic size", [app.shared[HEIGHT], Boolean(list())], [null, false]);
press(600);
moveTo(500, { pressed_button: null });
moveTo(400);
eq("a release outside the window ends the drag", app.shared[HEIGHT], null);
app.zoom = 0.8;
press(400);
moveTo(320);
release();
eq("window px are divided by the zoom", app.shared[HEIGHT], 24 + 100);
app.zoom = 1;
app.shared[HEIGHT] = 96;
const fresh = await load("dactyl-agents-list.js");
const again = fresh.agentsList({}, new fresh.AgentsSize());
eq("a new window reads the height from shared state", calls(all(again.el).find((x) => calls(x, "id")[0] === "agents-list"), "h")[0], 96);

app.side = { hidden: false };
app.shared.layout = "dactyl";
eq("the eye's menu, marked at the way in use", agentsMenu().map((i) => [i.label, i.current]), [["Below sessions", true], ["In place of sessions", false]]);
await agentsMenu()[1].work();
eq("choosing writes every dactyl layout and shows it so", [Object.keys(app.settings.layouts), app.settings.layouts["dactyl-glass"].activity_view, app.shared["dactyl.sidebar.mode"]],
  [["dactyl", "dactyl-glass", "dactyl-frost"], "replace", "activity"]);
app.options = { activity_view: "replace" };
eq("the mark follows", agentsMenu().map((i) => i.current), [false, true]);
toggleInSidebar();
eq("in place, the eye swaps the list", listSwapped(), false);
toggleInSidebar();
eq("and back", listSwapped(), true);
app.options = {};
eq("below, a list left swapped is not", listSwapped(), false);
app.agents = [blocked];
toggleInSidebar();
eq("below, the eye closes", app.shared[CLOSED], true);
toggleInSidebar();
eq("and opens", app.shared[CLOSED], false);
app.agents = [];
app.ran = [];
toggleInSidebar();
eq("with no agent it opens the popup instead", [app.shared[CLOSED], app.ran], [false, [["dactyl-topbar.activity"]]]);
app.side = { hidden: true };
app.ran = [];
await agentsMenu()[0].work();
eq("choosing with the sidebar hidden shows it", [app.ran[0], app.settings.layouts.dactyl.activity_view], [["layout.show", { id: "sidebar" }], "below"]);
app.side = null;

app.agents = [blocked];
const { default: Sidebar } = await load("sidebar.js");
const side = new Sidebar();
const cx = { bind_keys() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }), notify() {}, spawn() {}, sleep: async () => {}, timer: { after() {}, every() {} }, stop_propagation() {} };
side.init({}, cx);
const text = (body, id) => all(find(body, id)).flatMap((x) => x.kids).filter((k) => typeof k === "string");
let body = side.render(cx);
eq("the session's row leaves the words to the list", [ids(body).includes("studio-agents"), text(body, "space-s").includes("Needs permission")], [true, false]);
const badge = (body) => JSON.stringify(all(find(body, "f-activity")).map((x) => x.calls)).includes("needs-colour");
eq("and the eye carries no mark while it is open", badge(body), false);
app.shared[CLOSED] = true;
body = side.render(cx);
eq("closed, the row says it and the eye is marked", [text(body, "space-s").includes("Needs permission"), badge(body)], [true, true]);
app.shared[CLOSED] = false;
app.agents = [];
eq("without agents the sidebar is as before", ids(side.render(cx)).includes("studio-agents"), false);

const { activityCards } = await load("dactyl-activity-cards.js");
const view = { replies: { has: () => false, open: null, sel: null, whole: new Set(), takes: () => false, sentTo: () => null, see(cards) { this.cards = cards; } } };
const cards = () => { app.panes = app.panes.slice(); return activityCards({}, view, undefined, undefined, cx); };
app.agents = [idle, blocked];
app.panes = [pane("codex", { name: "Codex", key: "codex", agent: false }), pane("sh", { name: "zsh", agent: false })];
eq("the activity list has idle and unreporting agents, last", ids({ calls: [], kids: cards() }).filter((id) => /^(act-group|agent-)/.test(id)),
  ["act-group-blocked", `agent-${blocked.address}`, "act-group-idle", `agent-${idle.address}`, "act-group-unknown", "agent-codex"]);
app.ran = [];
view.replies.cards.find((c) => c.address === "codex").go();
eq("one with no status is shown and its pane selected", app.ran.at(-1), ["pane.focus", { pane: "xcodex" }]);
app.agents = Array.from({ length: 20 }, () => claude("idle"));
app.panes = [];
eq("twenty idle ones are folded to their heading", cards().length, 1);
eq("which the keyboard can stop on", view.replies.cards.map((c) => c.address), ["group:idle"]);
view.replies.cards[0].fold();
eq("and open", cards().length, 21);
finish();
