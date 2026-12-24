// run: node clients/linux/tools/test-blocks.mjs
import { parseBlocks, refusal, blockArgs, blockRows, anchorFor, shortReason } from "../shared/dactyl-blocks.js";

let failed = 0;
const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${name.padEnd(62)}${ok ? "yes" : `NO  got ${JSON.stringify(got)} want ${JSON.stringify(want)}`}`);
};

const shell = { flavor: "com.superlogical.terminal.shell", title: "Shell", state: "available" };
const listed = (types, creators) => parseBlocks(JSON.stringify({ block_types: [shell, ...types], creators }));
const clock = { flavor: "example.demo.clock", title: "Clock", description: "the time", state: "available", plugin: "clock" };
const files = { flavor: "example.demo.files", title: "example.demo.files", description: "a file list", state: "available" };

eq("the shell alone is an empty list", listed([]), []);
eq("text that is not the list is null", [parseBlocks("nope"), parseBlocks("{}"), parseBlocks("")], [null, null, null]);
eq("titles, with one made from a bare flavor", listed([clock, files]).map((b) => b.title), ["Clock", "Files"]);
eq("available has no reason", listed([clock])[0].reason, null);
eq("and nothing to refuse", refusal(listed([clock])[0]), null);
eq("open goes beside the pane, with no options", blockArgs(listed([clock])[0], "t3"), ["block", "new", "example.demo.clock", "--block", "t3", "--json"]);

for (const [reason, word] of [["plugin_crashed", "Crashed"], ["plugin_failed", "Stopped"], ["plugin_disabled", "Turned off"], ["other", "Unavailable"]]) {
  const b = listed([{ ...clock, state: `unavailable: ${reason}` }])[0];
  const title = reason === "plugin_failed" ? "Clock kept crashing and was stopped" : "Clock is unavailable";
  eq(`${reason} is shown as ${word}`, [b.reason, shortReason(b), refusal(b)?.title], [reason, word, title]);
}
eq("a stopped plugin names the command that restarts it",
  refusal(listed([{ ...clock, state: "unavailable: plugin_failed" }])[0]).body,
  `dactyl api call server.plugin_restart '{"name":"clock"}'`);

const schema = (s) => [{ flavors: [{ flavor: clock.flavor, options_schema: s }] }];
const filled = listed([clock], schema({ required: ["city"], properties: { city: { default: "Oslo" } } }))[0];
eq("a required option with a default is passed", blockArgs(filled, "t1"), ["block", "new", clock.flavor, '{"city":"Oslo"}', "--block", "t1", "--json"]);
const stuck = listed([clock], schema({ required: ["path"], properties: { path: { type: "string" } } }))[0];
eq("one without a default names the command", refusal(stuck), { title: "Clock needs options to open", body: `dactyl block new example.demo.clock '{"path":"..."}'` });
eq("a schema of true asks for nothing", listed([clock], schema(true))[0].needs, []);

const many = (n) => listed(Array.from({ length: n }, (_v, i) => ({ flavor: `a.b${i}`, title: `B${i}`, state: "available" })));
eq("no blocks, no group", blockRows([]), []);
eq("the first row carries the heading", blockRows(many(2)).map((r) => [r.label, r.head]), [["B0", "Blocks"], ["B1", ""]]);
eq("five fit", blockRows(many(5)).map((r) => r.label), ["B0", "B1", "B2", "B3", "B4"]);
eq("more than five end with a way to the rest", blockRows(many(9)).map((r) => [r.label, r.note]).slice(-2), [["B3", ""], ["More blocks...", "5"]]);

const spaces = [{ id: "s1", active: true, tabs: [{ id: "a", active: true }, { id: "b" }] }, { id: "s2", machine: "vps", tabs: [{ id: "c", active: true }] }];
const panes = [
  { pane: "1", tab: "a", terminal: "t1" }, { pane: "2", tab: "a", terminal: "t2", focused: true }, { pane: "3", tab: "a", terminal: null, mod: "x" },
  { pane: "4", tab: "c", terminal: "vps/t1", focused: true },
];
eq("beside the focused terminal of the shown tab", anchorFor(panes, spaces).pane.pane, "2");
eq("or beside the pane that was asked for", anchorFor(panes, spaces, "1").pane.pane, "1");
eq("a mod pane asked for falls back to a terminal", anchorFor(panes, spaces, "3").pane.pane, "2");
eq("the asked pane's own session", anchorFor(panes, spaces, "4").space.machine, "vps");
eq("no terminal, no anchor", anchorFor([], spaces).pane, null);

process.exit(failed ? 1 : 0);
