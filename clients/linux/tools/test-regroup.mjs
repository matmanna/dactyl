// run: node clients/linux/tools/test-regroup.mjs
// drags sessions between the groups of the sidebar
import { world, cx, draw, byId, fire, ran, tab, last, calls } from "./drawn.mjs";

let bad = 0;
const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`}`);
  if (!ok) bad++;
};

const PATH = "/a/dactyl/groups.json";
const files = {};
const said = [];
let refuse = false;
Object.assign(globalThis.H, {
  readTextFile: async (path) => files[path] ?? null,
  writeTextFile: async (path, text) => { if (refuse) throw new Error("no room"); files[path] = text; },
  notify: (n) => said.push(n.title),
});
const jobs = [];
let rev = 0;
const settle = async () => { while (jobs.length) await jobs.shift(); };

const space = (id, index, more) => ({ id, index, name: id, active: index === 1, folder: `/h/${id}`, tabs: [tab(`t-${id}`, 0)], ...more });
world.spaces = [space("a1", 1), space("a2", 2), space("b1", 3), space("loose", 4), space("loose2", 5), space("far", 6, { machine: "box" }), space("far2", 7, { machine: "box" })];
world.panes = [];
world.terminals = [];
const start = async (folded = false) => {
  files[PATH] = JSON.stringify({ list: [{ id: "a", name: "Alpha" }, { id: "b", name: "Beta", folded }], of: { a1: "a", a2: "a", b1: "b" } });
  cx.spawn = () => {};
  const view = await draw("sidebar.js");
  cx.spawn = (work) => jobs.push(work(cx));
  world.shared["dactyl.groups.rev"] = ++rev;
  view();
  await settle();
  ran();
  return view;
};
const held = { pressed_button: "left", click_count: 1, position: { x: 0, y: 0 }, local_position: { x: 0, y: 0 }, bounds: { width: 250, height: 30 } };
const drag = async (view, from, to) => {
  fire(byId(view(), from), "on_mouse_down", "left", held);
  fire(byId(view(), to), "on_mouse_move", held);
  const over = byId(view(), to);
  const row = to.startsWith("space-") ? byId(view(), `session-${to.slice(6)}`) : null;
  const lit = { line: (row?.kids ?? []).some((k) => last(k, "id") === "drop-line"), bg: calls(over, "bg").length > 0 };
  fire(byId(view(), to), "on_mouse_up", "left", held);
  await settle();
  return lit;
};
const of = () => JSON.parse(files[PATH]).of;

let view = await start();
let lit = await drag(view, "space-loose", "space-a2");
eq("a loose session let go on a grouped one joins that group, there", [of().loose, ran(), lit.line], ["a", ["space.move loose"], true]);

view = await start();
await drag(view, "space-a1", "space-b1");
eq("it goes from one group to another", [of().a1, of().a2], ["b", "a"]);

view = await start();
await drag(view, "space-a1", "space-loose");
eq("let go on a loose one, it leaves its group", ["a1" in of(), ran()], [false, ["space.move a1"]]);

view = await start(true);
lit = await drag(view, "space-loose", "-group-b");
eq("a group's name takes it too, also when folded", [of().loose, ran(), lit.bg], ["b", [], true]);

view = await start();
let before = files[PATH];
lit = await drag(view, "space-a1", "-group-a");
eq("its own group's name does nothing", [files[PATH] === before, lit.bg], [true, false]);

await drag(view, "space-a1", "space-a2");
eq("inside a group it is only moved", [files[PATH] === before, ran()], [true, ["space.move a1"]]);

lit = await drag(view, "space-far", "space-a1");
await drag(view, "space-far", "-group-b");
await drag(view, "space-a1", "space-far");
eq("another computer's sessions take no part", [files[PATH] === before, ran(), lit.line], [true, [], false]);
await drag(view, "space-far", "space-far2");
eq("among themselves they move, and no group is written", [files[PATH] === before, ran()], [true, ["space.move far"]]);

refuse = true;
await drag(view, "space-loose", "space-b1");
eq("a group that could not be saved is said", said, ["Not saved"]);
lit = await drag(view, "space-loose", "-group-b");
eq("and the session is back where it was", lit.bg, true);
refuse = false;

view = await start();
files[PATH] = "{ broken";
await drag(view, "space-loose", "space-b1");
lit = await drag(view, "space-loose", "-group-b");
eq("with a broken file nothing is written or moved, and the session is back", [files[PATH], ran(), lit.bg], ["{ broken", [], true]);

view = await start();
files[PATH] = JSON.stringify({ list: [{ id: "a", name: "Alpha" }], of: {} });
await drag(view, "space-loose", "-group-b");
eq("a group deleted meanwhile gets nobody", of(), {});

view = await start();
delete files[PATH];
await drag(view, "space-loose", "-group-b");
eq("a file that went away is not made again without its groups", files[PATH], undefined);

const gone = world.spaces[3];
view = await start();
before = files[PATH];
fire(byId(view(), "space-loose"), "on_mouse_down", "left", held);
fire(byId(view(), "-group-b"), "on_mouse_move", held);
world.spaces.splice(3, 1);
fire(byId(view(), "-group-b"), "on_mouse_up", "left", held);
await settle();
eq("a session closed during the drag is not written", files[PATH] === before, true);
world.spaces.splice(3, 0, gone);

// live sessions of a Rex server have no machine
world.spaces.push(space("rx0123abcd-1", 8, { machine: null }), space("rx0123abcd-2", 9, { machine: null }));
view = await start();
before = files[PATH];
ran();
lit = await drag(view, "space-a1", "space-rx0123abcd-1");
await drag(view, "space-rx0123abcd-1", "space-a1");
await drag(view, "space-rx0123abcd-1", "-group-b");
eq("a live Rex session takes no part", [files[PATH] === before, ran(), lit.line], [true, [], false]);
await drag(view, "space-rx0123abcd-1", "space-rx0123abcd-2");
eq("but moves among its server's", [files[PATH] === before, ran()], [true, ["space.move rx0123abcd-1"]]);

fire(byId(view(), "space-loose"), "on_mouse_down", "left", held);
fire(byId(view(), "-group-b"), "on_mouse_move", held);
for (const [f] of calls(byId(view(), "-group-b"), "on_hover")) f(false, cx);
eq("a name that the pointer left is not lit", calls(byId(view(), "-group-b"), "bg").length, 0);

world.spaces[0].tabs.push(tab("t-more", 1));
view = await start();
ran();
await drag(view, "tab-t-a1", "tab-t-more");
eq("tabs still move within their session", ran(), ["tab.move t-a1"]);

process.exit(bad ? 1 : 0);
