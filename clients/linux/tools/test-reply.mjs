// run: node clients/linux/tools/test-reply.mjs
// the keyboard in the activity list, and a reply from a card
import { readFileSync } from "node:fs";
import { check, eq, fakeClock, fakeHost, finish } from "./harness.mjs";

const screens = Object.fromEntries(JSON.parse(readFileSync(new URL("../../../services/bridge/screens.json", import.meta.url))).map((s) => [s.label, s]));
const clock = fakeClock();
const world = { all: [], screen: {}, ran: [], execs: [], argv: [], files: {}, result: { code: 0, stdout: "sent\n", stderr: "" }, shared: {}, core: "dactyl" };
globalThis.H = {
  terminals: () => world.all.map((t) => ({ ...t, status_ms: null })), agents: () => world.all.map((t) => ({ address: t.address, space_name: t.address, since: t.status_ms, report: t.report, status: t.report?.state })),
  panes: () => [{ pane: "p9", focused: true, terminal: "t9" }, ...(world.panes ?? [])], spaces: () => world.spaces ?? [], machines: () => [], theme: () => ({}),
  terminalRows: (address, from, count) => {
    const rows = world.screen[address].split("\n").map((line) => ({ cells: [...line].map((text) => ({ text, wide: false })), wrapped: false }));
    return { total: rows.length, rows: rows.slice(from, from + count) };
  },
  run: (name, args) => world.ran.push([name, args]),
  shared: (k) => world.shared[k], setShared: (k, v) => { world.shared[k] = v; },
  exec: async (command, args) => {
    world.argv.push([command, ...args]);
    if (args[1]?.includes("mktemp")) return { code: 0, stdout: "/run/dactyl-reply.1\n", stderr: "" };
    if (command === "rm") { delete world.files[`${args[1]}/text`]; return { code: 0, stdout: "", stderr: "" }; }
    world.execs.push([...args.slice(4), world.files[args[3]]]);
    return world.result;
  },
  writeTextFile: async (path, text) => { world.files[path] = text; },
  window: () => ({}), appHome: () => "/app", home: () => "/home/demo", checking: () => false, settings: () => ({}), layoutOptions: () => ({}), layout: () => null,
  readTextFile: async (f) => (f.endsWith("/core") ? world.core : null),
};
const load = fakeHost();
const { Replies, ASKED } = await load("dactyl-reply.js");
const { activityCards } = await load("dactyl-activity-cards.js");

let focused = false;
const tasks = [];
const cx = { notify() {}, bind_keys() {}, timer: clock, spawn: (fn) => tasks.push(fn(cx)), focus_handle: () => ({ focus: () => { focused = true; }, is_focused: () => focused }), stop_propagation() {} };
const settle = async () => { while (tasks.length) await tasks.shift(); };
let at = 0;
const put = (address, label, status) => {
  const s = screens[label];
  world.screen[address] = s?.screen ?? "";
  world.all = [...world.all.filter((t) => t.address !== address), { address, rows: (s?.screen ?? "").split("\n").length, turn: 1, status_ms: ++at, report: status ?? s.status }]
    .sort((a, b) => a.address.localeCompare(b.address));
};
let left = 0;
const view = { hover: null, replies: new Replies(cx, { leave: () => { left++; }, scroll() {} }) };
await settle();
const r = view.replies;
const words = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flat().flatMap(words));
const all = (node) => [node, ...(node?.kids ?? []).flat().filter((k) => k?.calls).flatMap(all)];
const draw = () => activityCards({}, view, undefined, undefined, cx);
const card = (address) => draw().find((row) => row.calls?.some(([n, id]) => n === "id" && id === `agent-${address}`));
const press = (key, more = {}) => { r.key({ key, ...more }, cx); draw(); };
const wait = (ms) => { clock.pass(ms, cx); draw(); };
const sent = () => world.ran.splice(0).map(([name, args]) => [name, args.keys ?? args.terminal ?? args.pane, args.keys ? args.terminal : undefined].filter(Boolean).join(" "));

put("t2", "claude bash");
put("t1", "claude queue");
put("t3", "", { state: "done", app: "bob" });
put("t4", "", { state: "working", app: "bob" });
draw();
check("no keys are shown before the list has the keyboard", !words(card("t1")).includes("go to pane"));
world.shared[ASKED] = Date.now();
r.wake(cx);
clock.pass(50, cx);
draw();
check("a key puts the keyboard in the list", focused);
eq("the keys are on the selected card only", ["t1", "t2", "t3", "t4"].filter((a) => words(card(a)).includes("go to pane")), [r.sel]);

r.sel = "t1";
press("1");
eq("words meant for a terminal answer nothing", sent(), []);
wait(2000);
check("the options are in the card as they are worded", ["webhooks", "Shares the existing workers", "mail"].every((w) => words(card("t1")).includes(w)));
press("2", { is_held: true });
eq("nor does a held key", sent(), []);
press("2");
eq("a number picks", sent(), ["terminal.send_key 2 t1"]);
check("the card shows what was sent", words(card("t1")).includes("You: mail"));
put("t1", "", { state: "working", app: "claude-code" });
draw();
wait(10);
eq("then the next card that waits is selected", r.sel, "t2");
press("a");
eq("a second press does not answer that one", sent(), []);
wait(2000);
press("r");
eq("a permission prompt takes no text", r.open, null);
wait(1500);
press("a");
eq("a approves", sent(), ["terminal.send_key 1 t2"]);
put("t2", "claude bash");
draw();
wait(2000);
press("d");
eq("d denies", sent(), ["terminal.send_key 4 t2"]);
wait(100);
put("t2", "claude edit");
press("d");
eq("not a prompt that was just drawn", sent(), []);
check("and the card says so", words(card("t2")).some((w) => w.includes("nothing was sent")));

wait(9000);
world.screen.t2 = screens["claude bash"].screen.replace("touch zero\n\u254c", `${Array(14).fill("touch zero").join("\n   ")}\n\u254c`);
put("t2", "claude bash");
world.screen.t2 = screens["claude bash"].screen.replace("touch zero\n\u254c", `${Array(14).fill("touch zero").join("\n   ")}\n\u254c`);
world.all.find((t) => t.address === "t2").rows += 13;
r.sel = "t2";
draw();
wait(2000);
check("a long prompt starts short, with no options", words(card("t2")).some((w) => /^Show all \d+ lines$/.test(w)) && !words(card("t2")).includes("No"));
press("a");
eq("approving shows the rest first", sent(), []);
check("then the options are there", words(card("t2")).includes("No"));
press("a");
eq("and a answers", sent(), ["terminal.send_key 1 t2"]);

put("t2", "", { state: "working", app: "claude-code" });
wait(3000);
r.sel = "t3";
wait(1500);
press("r");
eq("r opens a field", r.open, "t3");
check("in that card", all(card("t3")).some((n) => n.kind === "textarea"));
press("1");
eq("keys in the field are text", sent(), []);
r.send(cx);
await settle();
eq("nothing is sent without text", world.execs, []);
r.input.set_value("add a test\nthen push");
world.result = { code: 1, stdout: "", stderr: "rex: the agent is working, so nothing was sent\n" };
r.send(cx);
r.send(cx);
await settle();
const id = `${H.agents().find((a) => a.address === "t3").since}-00000000`;
eq("one enter runs the command once, for the turn that was read", world.execs.splice(0),
  [["/home/demo/.local/bin/dactyl", "prompts", "reply", `--id=${id}`, "t3", "-", "add a test\nthen push"]]);
check("the text is on no command line", world.argv.length === 3 && !world.argv.flat().some((a) => a.includes("add a test")), world.argv);
eq("and in no file afterwards", world.files, {});
check("a refusal is in the card", words(card("t3")).includes("The agent is working, so nothing was sent"));
eq("and the text stays", [r.open, r.input.value()], ["t3", "add a test\nthen push"]);
world.result = { code: 0, stdout: "sent\n", stderr: "" };
put("t3", "", { state: "done", app: "bob" });
draw();
r.send(cx);
await settle();
eq("a second enter answers what the card shows by then", world.execs.splice(0)[0][3], `--id=${H.agents().find((a) => a.address === "t3").since}-00000000`);
eq("a sent reply closes the field", r.open, null);
check("and shows in the card", words(card("t3")).includes("You: add a test then push"));

const python = readFileSync(new URL("../../../compat/rex-cli/agentprompts.py", import.meta.url), "utf8");
const unread = python.match(/^UNREAD = "(.*)"$/m)[1];
const sendUnread = async (text) => {
  press("r");
  wait(1500);
  press("r");
  r.input.set_value(text);
  world.result = { code: 1, stdout: "", stderr: `${unread}\n` };
  r.send(cx);
  await settle();
  draw();
};
await sendUnread("next");
const flag = (e) => e.includes("--unread-input");
eq("an input that cannot be read is not sent to at first", world.execs.splice(0).map(flag), [false]);
check("the card says what enter would do", words(card("t3")).includes("Its input can't be read. Unsent text there would be sent too.") && words(card("t3")).includes("send anyway"));
r.send(cx);
await settle();
eq("the same enter held down sends nothing", world.execs, []);
wait(1500);
world.result = { code: 1, stdout: "", stderr: "rex: another program runs in its pane now, so nothing was sent\n" };
r.send(cx);
await settle();
draw();
eq("a second enter sends anyway, to the turn that was read", world.execs.splice(0).map((e) => [e[3], e[4]]), [[`--id=${H.agents().find((a) => a.address === "t3").since}-00000000`, "--unread-input"]]);
check("another refusal does not offer it", words(card("t3")).includes("Another program runs in its pane now, so nothing was sent") && !words(card("t3")).includes("send anyway"));
wait(1500);
r.send(cx);
await settle();
eq("and the next enter is a plain one", world.execs.splice(0).map(flag), [false]);
world.result = { code: 1, stdout: "", stderr: "rex: there is unsent text in its input, so nothing was sent\n" };
r.send(cx);
await settle();
draw();
check("a draft that was seen is never sent to anyway", !r.anyway && !words(card("t3")).includes("send anyway"));
wait(1500);
r.send(cx);
await settle();
eq("on the second enter either", world.execs.splice(0).map(flag), [false, false]);
world.result = { code: 1, stdout: "", stderr: `${unread}\n` };
r.send(cx);
await settle();
check("it is offered again for a new refusal", r.anyway);
r.input.changed(null, cx);
eq("other text has to be asked about again", [r.anyway, r.refused], [null, null]);
r.stop(cx);
wait(1500);
world.execs.length = 0;
world.result = { code: 0, stdout: "sent\n", stderr: "" };
press("r");
wait(1500);
press("escape");
eq("escape leaves the field first", [r.open, left], [null, 0]);
press("escape");
eq("then the list", left, 1);

press("enter");
eq("enter goes to the pane", sent(), ["agent.focus t3"]);
const tab = { id: "b1", named: false, title: "\u03c0 > Fix the cart total" };
const drawn = H.agents;
H.agents = () => drawn().map((a) => ({ ...a, space: "s1", tab: "b1", tab_name: "2" }));
world.spaces = [{ id: "s1", tabs: [tab] }];
world.panes = [{ pane: "p3", terminal: "t3", program: { key: "omp", name: "omp", agent: true }, title: tab.title, cwd: "/home/demo/shop" }];
check("a card in a tab nobody named has the agent's title", words(card("t3")).includes("Fix the cart total") && !words(card("t3")).includes("2"));
tab.named = true;
check("else the name it was given", words(card("t3")).includes("2"));
H.agents = drawn;

world.core = "herdr";
const other = { hover: null, replies: new Replies(cx, { leave() {}, scroll() {} }) };
await settle();
eq("a herdr-core window has no reply", other.replies.takes("t3"), false);
finish();
