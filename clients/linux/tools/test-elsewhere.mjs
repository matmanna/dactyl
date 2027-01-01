// run: node clients/linux/tools/test-elsewhere.mjs
// moves between sessions of another machine and of a Rex server: what is asked of whom, in which order, and what is said
import { eq, check, finish, fakeHost } from "./harness.mjs";

const app = {};
const tab = (id, more = {}) => ({ id, name: id, named: true, ...more });
const reset = () => {
  Object.assign(app, {
    spaces: [
      { id: "s", name: "shop", active: true, tabs: [tab("a", { active: true }), tab("b")] }, { id: "o", name: "docs", tabs: [tab("x")] },
      { id: "box/s1", name: "api", machine: "box", tabs: [tab("box/f"), tab("box/g")] }, { id: "box/s2", name: "jobs", machine: "box", tabs: [tab("box/h")] },
      { id: "rx01234567-1", name: "beta", tabs: [tab("r")] }, { id: "rx01234567-2", name: "alpha", tabs: [tab("q"), tab("q2")] },
    ],
    panes: [["t1", "a"], ["t2", "b"], ["t3", "x"], ["box/t1", "box/f"], ["box/t2", "box/g"], ["box/t3", "box/h"], ["box/t4", "box/f"], ["t5", "r"], ["t6", "q"], ["t7", "q2"], ["t8", "q"]]
      .map(([terminal, at]) => ({ pane: `p-${terminal}`, terminal, tab: at, title: terminal, name: null, program: {} })),
    terminals: [["t5", "b5"], ["t6", "b6"], ["t7", "b7"], ["t8", "b8"]].map(([address, block]) => ({ address, labels: { "rex.block": block } })),
    shared: { "dactyl.rex.servers": [{ id: "01234567", name: "mini", state: "connected", moves: ["session", "split"] }] },
    focused: { pane: "p-t1", tab: "a", space: "s" }, ran: [], notes: [], calls: [], files: {}, answer: null,
  });
};
reset();
globalThis.H = {
  spaces: () => structuredClone(app.spaces), panes: () => structuredClone(app.panes), terminals: () => structuredClone(app.terminals), focused: () => app.focused, machines: () => [],
  shared: (k) => app.shared[k], setShared: (k, v) => { app.shared[k] = v; }, checking: () => false, appHome: () => "/app", home: () => "/home/me", run: (...a) => app.ran.push(a), notify: (n) => app.notes.push(n),
  readTextFile: async (path) => app.files[path] ?? null, writeTextFile: async (path, text) => { app.files[path] = text; },
  exec: async (cmd, args) => {
    if (cmd === "sh" && args[1].includes("mktemp")) return { code: 0, stdout: `/run/${app.calls.length}\n`, stderr: "" };
    if (cmd === "rm") return { code: 0, stdout: "" };
    if (args.includes("state-dir")) return { code: 0, stdout: "/state\n", stderr: "" };
    const from = cmd === "sh" ? app.files[args.find((a) => /^\/run\/.*text$/.test(a))] : null;
    const call = { args, text: from && JSON.parse(from) };
    app.calls.push(call);
    return app.answer(call);
  },
};
const load = fakeHost({});
const { Moves } = await load("dactyl-moves.js");
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const cx = { spawn: (f) => f(cx), sleep: (ms) => wait(ms >= 500 ? 20 : 0) };
const ok = (out = {}) => ({ code: 0, stdout: JSON.stringify(out), stderr: "" });
const after = (word, { args }) => args.slice(args.indexOf(word));
const said = () => app.notes.map((n) => [n.title, n.body]);
const numbers = () => app.notes.map((n) => /undo_move:(\d+)$/.exec(n.action?.name ?? "")?.[1]).filter(Boolean);
const put = (id, into) => {
  app.spaces.forEach((s) => { s.tabs = s.tabs.filter((t) => t.id !== id); });
  app.spaces.find((s) => s.id === into)?.tabs.push(tab(id));
  app.spaces = app.spaces.filter((s) => s.tabs.length);
};
const start = (answer) => { reset(); app.answer = answer; return new Moves({ list: [] }); };

// another machine
let moves = start(({ args }) => {
  if (args.includes("restore")) return ok({ closed_sessions: [] });
  put("box/g", "box/s2");
  return ok({ window_id: "window:g", undo: { sent: { tab: "g", to: "s2" } } });
});
await moves.add({ tab: "box/g", into: "box/s2" }, cx);
eq("the machine's own layout is changed", after("-S", app.calls[0]), ["-S", "box", "window", "move", "window:box/g", "--to=session:box/s2", "--json"]);
eq("the notice is the usual one", said(), [["box/g moved to jobs", undefined]]);
moves.run(`undo_move:${numbers()[0]}`, cx);
await moves.line;
eq("undo goes to that machine too", [after("-S", app.calls[1]), app.calls[1].text], [["-S", "box", "window", "restore", "--json"], { sent: { tab: "g", to: "s2" } }]);

moves = start(() => { app.panes.find((p) => p.terminal === "box/t2").tab = "box/f"; return ok({ window_id: "window:f", undo: {} }); });
await moves.add({ tab: "box/g", way: "up", beside: "box/t1", shown: "box/f" }, cx);
eq("a tab goes into a split there, and its pane is focused", [after("window", app.calls[0]), app.ran], [["window", "join", "window:box/g", "above", "block:box/t1", "--json"], [["pane.focus", { pane: "p-box/t2" }]]]);

// a rex server
moves = start(({ text }) => {
  if (text.do === "undo") { app.spaces.push({ id: "rx01234567-1", name: "beta", tabs: [tab("r")] }); return ok({ renamed: {} }); }
  put("r", "rx01234567-2");
  return ok({ window_id: "window:r", undo: { kind: "transfer" } });
});
app.spaces.forEach((s) => { s.active = s.id === "rx01234567-1"; s.tabs[0].active = true; });
await moves.add({ tab: "r", into: "rx01234567-2" }, cx);
eq("the bridge is asked", [after("arrange", app.calls[0]), app.calls[0].text], [["arrange", "01234567", "--state", "/state"], { do: "move", tab: "r", to: "rx01234567-2" }]);
eq("a session without tabs stays on its server", said(), [["r moved to alpha", "beta has no tabs now. It stays on mini, not in the sidebar"]]);
app.ran = [];
put("r", "gone");
moves.run("undo_move", cx);
await moves.line;
eq("undo brings it back into view", [app.calls[1].text, app.ran], [{ do: "undo", undo: { kind: "transfer" } }, [["space.select", { id: "rx01234567-1" }], ["tab.select", { id: "r" }]]]);

moves = start(() => { app.panes.find((p) => p.terminal === "t8").tab = "new"; return ok({ window_id: "window:new", undo: {} }); });
for (const place of [{ after: null }, { after: "q2" }, {}]) { app.panes.find((p) => p.terminal === "t8").tab = "q"; await moves.add({ pane: "p-t8", ...place }, cx); }
eq("a pane is named by its block, and its place by the tab before", app.calls.map((c) => c.text), [{ do: "part", terminal: "t8", after: null, block: "b8" }, { do: "part", terminal: "t8", after: "q2", block: "b8" }, { do: "part", terminal: "t8", block: "b8" }]);

// a tab that comes out of a split again is a new window on a rex server
moves = start(({ text }) => {
  if (text.do === "undo") return ok({ renamed: text.undo.kind === "join" ? { "window:one": "window:two" } : {} });
  return ok({ window_id: "window:q", undo: { kind: text.do, window: "window:one" } });
});
await moves.add({ tab: "q2", into: "rx01234567-1" }, cx);
await moves.add({ tab: "q2", way: "left", beside: "t6", shown: "q" }, cx);
moves.run("undo_move", cx);
moves.run("undo_move", cx);
await moves.line;
eq("an older undo knows its new name", app.calls.slice(2).map((c) => [c.text.undo.kind, c.text.undo.window]), [["join", "window:one"], ["move", "window:two"]]);

// slow ones
const gate = () => { let open; const shut = new Promise((done) => { open = done; }); return { shut, open }; };
const order = [];
let held = gate();
moves = start(async ({ args, text }) => {
  const what = args.includes("restore") || text?.do === "undo" ? "undo" : args.includes("box") ? "far" : "here";
  order.push(`${what} asked`);
  if (what === "far") { await held.shut; put("box/g", "box/s2"); }
  if (what === "here") put("b", "o");
  order.push(`${what} done`);
  return ok({ window_id: what === "far" ? "window:g" : "window:b", undo: {} });
});
const slow = moves.add({ tab: "box/g", into: "box/s2", key: 7 }, cx);
moves.run("undo_move", cx);
await wait(40);
eq("one that takes long is shown, and undo waits for it", [said(), order], [[["Moving...", "Waiting for box"]], ["far asked"]]);
await moves.add({ tab: "b", into: "o" }, cx);
eq("it holds up no other server", [order, app.shared["dactyl.move.done"]], [["far asked", "here asked", "here done"], undefined]);
const waits = app.notes.filter((n) => /move_wait/.test(n.action?.name)).map((n) => Number(n.action.name.split(":")[1]));
held.open();
await slow;
await moves.line;
eq("the undo comes after its move", order.slice(3), ["far done", "undo asked", "undo done"]);
eq("the notices of the wait go", [waits.every((n) => app.shared["dactyl.move.waited"].includes(n)), app.shared["dactyl.move.done"]], [true, 7]);
eq("the move here is still there to take back", moves.undos.map((u) => u.on), [""]);

held = gate();
moves = start(async ({ args }) => {
  order.push(args.includes("restore") ? "undo" : "move");
  if (!args.includes("restore")) await held.shut;
  return { code: 1, stdout: "", stderr: "Error: box is not connected\n" };
});
order.length = 0;
moves.add({ tab: "box/g", into: "box/s2" }, cx);
moves.run("undo_move", cx);
held.open();
await moves.line;
eq("a move that failed leaves nothing to take back", [order, said().filter(([t]) => t !== "Moving..."), moves.undos], [["move"], [["Not moved", "box is not connected"]], []]);

moves = start(() => ({ code: 4, stdout: "", stderr: "rex: lost box, so it is not known whether this was done\n" }));
await moves.add({ tab: "box/g", into: "box/s2" }, cx);
eq("a lost answer is told as such", said(), [["Not known if box/g moved", "The connection to box was lost"]]);
check("and never as moved", !moves.undos.length);

moves = start(() => { app.panes.find((p) => p.terminal === "box/t4").tab = "box/n"; return ok({ window_id: "window:n", undo: {} }); });
await moves.add({ pane: "p-box/t4" }, cx);
const [n] = numbers();
app.answer = () => ({ code: 4, stdout: "", stderr: "rex: lost box, so it is not known whether this was done\n" });
app.notes = [];
moves.run(`undo_move:${n}`, cx);
await moves.line;
eq("nor is an undo", [said(), moves.undos.length], [[["Not known if the move was undone", "The connection to box was lost"]], 1]);
app.answer = () => ok({});
app.notes = [];
moves.run(`undo_move:${n}`, cx);
moves.run(`undo_move:${n}`, cx);
await moves.line;
moves.run(`undo_move:${n}`, cx);
await moves.line;
eq("it can be tried again, is made once, and a second press does nothing", [said(), moves.undos, app.calls.length], [[], [], 3]);

moves = start(() => ({ code: -1, stdout: "", stderr: "" }));
await moves.add({ tab: "q2", into: "rx01234567-1" }, cx);
eq("a command that its time limit ended says nothing of the move", said(), [["Not known if q2 moved", "The connection to mini was lost"]]);

let asks = 0;
moves = start(() => {
  asks += 1;
  if (asks === 2) throw new Error("timed out");
  if (asks === 1) put("q2", "rx01234567-1");
  return ok({ window_id: "window:q2", undo: {} });
});
await moves.add({ tab: "q2", into: "rx01234567-1" }, cx);
await moves.add({ undo: "last" }, cx);
app.notes = [];
await moves.add({ undo: "last" }, cx);
eq("an undo that broke off can be asked for again", [asks, said(), moves.undos], [3, [], []]);

// the tab in view goes to another session and into a split there, and both are taken back
moves = start(({ text }) => {
  if (text.do === "move") put("r", "rx01234567-2");
  if (text.do === "join") { app.panes.find((p) => p.terminal === "t5").tab = "q"; put("r", "nowhere"); }
  if (text.undo?.kind === "join") { app.panes.find((p) => p.terminal === "t5").tab = "r-new"; put("r-new", "rx01234567-2"); return ok({ renamed: { "window:one": "window:two" }, tabs: { r: "r-new" } }); }
  if (text.undo?.kind === "move") { app.spaces.push({ id: "rx01234567-1", name: "beta", tabs: [] }); put("r-new", "rx01234567-1"); return ok({}); }
  return ok({ window_id: text.do === "join" ? "window:q" : "window:r", undo: { kind: text.do, window: "window:one" } });
});
app.spaces.forEach((s) => { s.active = s.id === "rx01234567-1"; s.tabs[0].active = true; });
await moves.add({ tab: "r", into: "rx01234567-2" }, cx);
await moves.add({ tab: "r", way: "left", beside: "t6", shown: "q" }, cx);
await moves.add({ undo: "last" }, cx);
app.ran = [];
await moves.add({ undo: "last" }, cx);
eq("the view goes back with the tab, by the name it has now", app.ran, [["space.select", { id: "rx01234567-1" }], ["tab.select", { id: "r-new" }]]);
finish();
