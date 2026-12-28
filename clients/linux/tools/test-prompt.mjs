// run: node clients/linux/tools/test-prompt.mjs
// the prompt in an agent's card and the two answers, on screens saved from real agents
import { readFileSync } from "node:fs";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const screens = Object.fromEntries(JSON.parse(readFileSync(new URL("../../../services/bridge/screens.json", import.meta.url))).map((s) => [s.label, s]));
const load = fakeHost();
const world = { terminal: null, screen: "", sent: [] };
globalThis.H = {
  terminals: () => [world.terminal],
  agents: () => [{ address: world.terminal?.address, since: world.terminal?.status_ms }],
  terminalRows: (_t, from, count) => {
    const rows = world.screen.split("\n").map((line) => ({ cells: [...line].map((text) => ({ text, wide: false })), wrapped: false }));
    return { total: rows.length, rows: rows.slice(from, from + count) };
  },
  run: (name, args) => world.sent.push([name, args]),
};
const { parse, parseQuestion, tag, replyTo, promptOf, promptIn, answer, wasRefused, forgetPrompt } = await load("dactyl-prompt.js");

let now = 1_000_000;
Date.now = () => now;
let asked = 0;
const show = (label, more = {}) => {
  const s = screens[label];
  world.screen = s.screen;
  world.terminal = { address: "t1", rows: s.screen.split("\n").length, turn: 1, status_ms: ++asked, report: s.status ?? null, ...more };
};
const timers = [];
const cx = { notify() {}, timer: { after: (_ms, fn) => timers.push(fn) } };

for (const [label, no] of [["claude bash", "4"], ["claude lines", "4"], ["claude rule in command", "4"], ["claude write", "3"], ["claude edit", "3"]]) {
  const found = parse(screens[label].screen.split("\n"));
  eq(`${label}: the two keys`, [found?.yes, found?.no], ["1", no]);
}
for (const label of ["claude too tall", "claude tall plan", "claude checkboxes", "claude queue typed", "claude amending", "codex", "opencode", "crush"]) {
  eq(`${label}: only its pane`, parse(screens[label].screen.split("\n")), null);
  show(label);
  eq(`${label}: no answers in its card`, promptIn("t1", null), null);
}
const bash = screens["claude bash"].screen;
for (const [what, from, to] of [["another first option", "1. Yes", "1. Yes, always"], ["no in another place", "4. No", "4. Yes"], ["a title it does not know", "Bash command", "Web command"], ["a hidden direction mark", "touch zero\n", "touch \u202ezero\n"]]) {
  check(`${what} is not answered`, bash.includes(from) && parse(bash.replaceAll(from, to).split("\n")) === null);
}

show("claude bash");
check("the card has the whole prompt", promptOf("t1").lines.join("\n").includes("touch zero"));
show("claude bash", { report: { ...screens["claude bash"].status, kind: "question" } });
eq("a question is not a permission", promptOf("t1"), null);
eq("a permission prompt shows its options", parse(bash.split("\n")).options.map((o) => o.label).slice(0, 1).concat(parse(bash.split("\n")).options.length), ["Yes", 4]);
for (const [label, options, own] of [
  ["claude queue", ["webhooks", "mail", "Type something else"], "3"], ["claude two questions", ["webhooks", "mail", "Type something else"], "3"],
  ["claude submit answers", ["Submit answers", "Cancel"], null], ["claude plan", ["Yes, and use auto mode", "Yes, manually approve edits", "Tell Claude what to change"], "3"],
]) {
  show(label);
  const found = promptOf("t1");
  eq(`${label}: its options`, [found?.options.map((o) => o.label), found?.own, found?.yes], [options, own, undefined]);
}
show("claude tall plan");
eq("a plan cut to fit the screen takes no text", replyTo("t1"), null);
eq("a plan with an arrow is not whole", parseQuestion(screens["claude plan"].screen.replace("cover both with tests", "cover both with tests  \u2193").split("\n")), null);
show("claude queue");
eq("what an option means is there too", promptOf("t1").options[0], { label: "webhooks", more: "Shares the existing workers" });
eq("a question is named as the command does", tag(1700000000000, "Which queue?", "caf\u00e9", "mail"), "1700000000000-cd1a2ca3");
eq("text answers it", replyTo("t1"), promptOf("t1").id);
show("claude bash");
eq("no text for a permission prompt", replyTo("t1"), null);
for (const state of ["done", "idle", "error"]) {
  show("claude bash", { status_ms: 9, report: { app: "bob", state } });
  eq(`any agent that is ${state} takes text`, replyTo("t1"), "9-00000000");
}
show("claude bash", { report: { app: "bob", state: "working" } });
eq("one at work takes none", replyTo("t1"), null);
show("claude bash", { report: null });
eq("nor does one that reports nothing", replyTo("t1"), null);
show("claude bash", { address: "box/t1", report: { state: "done" } });
eq("nor one on another machine", replyTo("box/t1"), null);
show("claude bash", { report: { ...screens["claude bash"].status, app: "other" } });
eq("another program's words are not claude code's", promptOf("t1"), null);
show("claude bash", { report: { ...screens["claude bash"].status, state: "working" } });
eq("an agent at work asks nothing", promptOf("t1"), null);
show("claude bash", { address: "box/t1" });
eq("a terminal on another machine is answered there", promptOf("box/t1"), null);
show("claude bash");
world.screen = bash.replace("touch zero\n\u254c", `${Array(14).fill("touch zero").join("\n   ")}\n\u254c`);
eq("a long prompt is read whole", promptOf("t1").lines.filter((l) => l.includes("touch zero")).length, 14);

const read = (label) => { show(label); const p = promptIn("t1", cx); now += 2000; return p; };
let p = read("claude bash");
answer("t1", p, "1", cx);
eq("approve presses yes", world.sent.splice(0), [["terminal.send_key", { keys: "1", terminal: "t1" }]]);
p = read("claude edit");
answer("t1", p, p.no, cx);
eq("deny presses no", world.sent.splice(0), [["terminal.send_key", { keys: "3", terminal: "t1" }]]);

p = read("claude bash");
show("claude rule in command");
answer("t1", p, "1", cx);
eq("another prompt gets no key", world.sent.splice(0), []);
check("and the card says so", wasRefused("t1"));
now += 7000;
check("for a while", !wasRefused("t1"));
p = read("claude bash");
show("claude bash");
answer("t1", p, "1", cx);
eq("the same question asked a second time gets no key", world.sent.splice(0), []);
p = read("claude bash");
show("claude too tall");
answer("t1", p, "1", cx);
world.terminal = null;
globalThis.H.terminals = () => [];
answer("t1", p, "1", cx);
eq("nor does a prompt that is gone", world.sent.splice(0), []);
globalThis.H.terminals = () => [world.terminal];

show("claude write");
p = promptIn("t1", cx);
now += 300;
answer("t1", p, "1", cx);
eq("a click right after the prompt changed is not an answer to it", world.sent.splice(0), []);
now += 600;
answer("t1", p, "1", cx);
eq("a later one is", world.sent.splice(0).length, 1);

forgetPrompt("t1");
timers.length = 0;
show("claude bash");
world.screen = "at work";
eq("nothing to draw before the dialog is there", promptIn("t1", cx), null);
eq("it looks again", timers.length, 1);
for (let i = 0; i < 40 && timers.length; i++) { timers.shift()(cx); promptIn("t1", cx); }
eq("but not for ever", timers.length, 0);
finish();
