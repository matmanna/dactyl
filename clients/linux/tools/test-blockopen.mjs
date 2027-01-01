// run: node clients/linux/tools/test-blockopen.mjs
// opens a block whose plugin stopped after the list was read, against stand-ins for herdr-app
import { check, eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost();
const world = { shared: {}, toasts: [], ran: [], calls: [], stopped: true };
const clock = { flavor: "example.demo.clock", title: "Clock", state: "available", plugin: "clock" };
const refused = 'Error: block_unavailable: cannot create a block of flavor "example.demo.clock": unavailable: plugin_failed (it kept failing, so it is not started again)';
const answer = (args) => {
  const line = args.filter((a) => !/\/rex$|^-B$/.test(a)).join(" ");
  world.calls.push(line);
  const ok = (stdout) => ({ code: 0, stdout, stderr: "" });
  if (line.startsWith("block types")) return ok(JSON.stringify({ block_types: [{ ...clock, state: world.stopped ? "unavailable: plugin_failed" : "available" }] }));
  if (line.startsWith("config check")) return ok('{"path":"/i.lua","issues":[]}');
  if (line.startsWith("api call server.plugin_restart")) { world.stopped = false; return ok("{}"); }
  if (line === "open --among=") return ok('{"open":"pane","argv":["surf"],"title":"surf"}');
  if (world.print) return ok(JSON.stringify(world.print));
  return world.stopped ? { code: 1, stdout: "", stderr: refused } : ok('{"argv":["x"]}');
};
globalThis.H = {
  exec: async (_command, args) => answer(args), run: (...a) => world.ran.push(a), notify: (t) => world.toasts.push(t),
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; },
  panes: () => [{ pane: "p1", terminal: "t1", tab: "tb", focused: true }],
  spaces: () => [{ id: "s", active: true, tabs: [{ id: "tb", active: true }] }],
  readTextFile: async () => null, appHome: () => "/a", home: () => "/h", checking: () => false,
};

const { openBlock, restartAndOpen, blocks } = await load("dactyl-blockopen.js");
const { parseBlocks } = await load("dactyl-blocks.js");
const old = parseBlocks(JSON.stringify({ block_types: [clock] }))[0];

await openBlock(old, { pane: "p1" });
const toast = world.toasts.at(-1);
check("a stopped plugin is offered a restart", toast?.title === "Clock did not open" && toast.action?.name === "dactyl-topbar.restart_block", toast);
check("the command's own error is not shown", !toast?.body.includes("block_unavailable"), toast);
check("and the list is read again", blocks()[0]?.reason === "plugin_failed", blocks());
check("nothing opens yet", world.ran.length === 0, world.ran);

await restartAndOpen();
check("clicking it restarts the plugin", world.calls.includes('api call server.plugin_restart {"name":"clock"}'), world.calls);
check("then opens the block asked for", world.ran.length === 1 && world.ran[0][0] === "pane.split" && world.ran[0][1].pane === "p1", world.ran);
check("and the list says available", blocks()[0]?.reason === null, blocks());
await restartAndOpen();
check("a second click does nothing", world.ran.length === 1, world.ran);

world.stopped = true;
world.toasts.length = 0;
await openBlock({ ...old, plugin: "" }, { pane: "p1" });
check("other errors are only shown", world.toasts.length === 1 && !world.toasts[0].action, world.toasts);

world.ran.length = 0;
await openBlock(parseBlocks('{"block_types":[{"flavor":"dev.dactyl.browser","title":"Browser","state":"available"}]}')[0], { pane: "p1", place: "tab" });
check("the browser row starts the program that shows pages", world.calls.at(-1) === "open --among="
  && world.ran[0]?.[0] === "tab.new" && world.ran[0][1].argv[0] === "surf", [world.calls, world.ran]);

const file = parseBlocks('{"block_types":[{"flavor":"dactyl.file.ideas","title":"Ideas","state":"available"}]}')[0];
const made = { mod: "dactyl-block-file", props: { file: "/h/ideas.block.json" } };
world.print = { ...made, open: [] };
world.ran.length = 0;
await openBlock(file, { pane: "p1" });
eq("a block file opens as the mod that draws it", world.ran, [["pane.split", { direction: "right", pane: "p1", ...made }]]);
world.print = { ...made, open: ["p1"] };
world.ran.length = 0;
await openBlock(file, { pane: "p1", place: "tab" });
eq("one that is open is brought back", world.ran, [["pane.focus", { pane: "p1" }]]);

finish();
