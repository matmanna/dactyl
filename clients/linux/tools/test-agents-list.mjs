// run: node clients/linux/tools/test-agents-list.mjs
// the agents list under the sessions, and idle agents in the activity list
import { eq, finish, fakeHost } from "./harness.mjs";

const app = { shared: {}, ran: [], options: {}, agents: [], panes: [], reports: [] };
const spaces = () => [{ id: "s", name: "shop", folder: "/w", active: true, tabs: [
  { id: "a", name: "checkout", named: true, active: true }, { id: "b", name: "2", named: false }] }];
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces, agents: () => app.agents, panes: () => app.panes, terminals: () => app.reports,
  focused: () => null, layout: () => null, settings: () => ({}), shared: (k) => app.shared[k] ?? null, setShared: (k, v) => { app.shared[k] = v; },
  checking: () => false, appHome: () => "/app", home: () => "/home/me", props: () => ({}), theme: () => ({}), run: (...a) => app.ran.push(a),
  openOverlay: () => "o1", closeOverlay() {}, notify() {}, readTextFile: async () => null, writeTextFile: async () => {},
  exec: async () => ({ code: 0, stdout: "", stderr: "" }), layoutOptions: () => ({ reduce_motion: "on", ...app.options }), keys: () => [], layouts: () => [],
  commands: () => [], telemetry: () => null, themes: () => [], machines: () => [], window: () => ({ visible: true, active: true, platform: "linux" }),
  updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};
const load = fakeHost({ "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });
const { agentRows, agentsList, rowLimit, FOLDED } = await load("dactyl-agents-list.js");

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
eq("a plain terminal is not listed", rows.some((r) => r.address === "sh"), false);

const draw = () => { app.panes = app.panes.slice(); return agentsList({}); };
const all = (node) => (node?.calls ? [node, ...node.kids.flatMap(all)] : []);
const calls = (node, name) => node.calls.filter(([x]) => x === name).map((c) => c[1]);
const ids = (node) => all(node).map((x) => calls(x, "id")[0]).filter(Boolean);
const find = (node, id) => all(node).find((x) => calls(x, "id")[0] === id);

app.agents = [];
eq("no agent reports: no section, though one says nothing", draw(), null);
app.agents = [idle];
eq("only idle agents are still listed", [...draw().listed], [idle.address, "codex"]);
app.options = { agents_list: false };
eq("switched off: no section", draw(), null);
app.options = {};

app.agents = [...Array.from({ length: 20 }, () => claude("idle")), blocked];
app.panes = [];
const many = draw();
eq("twenty idle agents do not push the urgent one away", [ids(many.el)[2], ids(many.el).length, many.listed.size], [`agents-${blocked.address}`, 10, 7]);
app.ran = [];
find(many.el, `agents-${blocked.address}`).calls.find(([x]) => x === "on_click")[1]();
eq("a click goes to the agent", app.ran, [["agent.focus", { terminal: blocked.address }]]);
eq("and the rest are a press away", all(find(many.el, "agents-more")).flatMap((x) => x.kids).filter((k) => typeof k === "string"), ["14 more"]);
eq("rows fit the height", [rowLimit(900), rowLimit(500), rowLimit(300)], [8, 6, 3]);
app.shared[FOLDED] = true;
eq("folded, nothing is said in it", draw().listed.size, 0);
app.shared[FOLDED] = false;

app.agents = [blocked];
const { default: Sidebar } = await load("sidebar.js");
const side = new Sidebar();
const cx = { bind_keys() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }), notify() {}, spawn() {}, sleep: async () => {}, timer: { after() {}, every() {} }, stop_propagation() {} };
side.init({}, cx);
const text = (body, id) => all(find(body, id)).flatMap((x) => x.kids).filter((k) => typeof k === "string");
let body = side.render(cx);
eq("the session's row leaves the words to the list", [ids(body).includes("studio-agents"), text(body, "space-s").includes("Needs permission")], [true, false]);
app.shared[FOLDED] = true;
body = side.render(cx);
eq("and says them again while the list is folded", text(body, "space-s").includes("Needs permission"), true);
app.shared[FOLDED] = false;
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
