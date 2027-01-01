// run: node clients/linux/tools/test-ports-buttons.mjs
// presses forward, send and stop with a cx that stops working once its call returns, as in the app
import { check, eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "main.js": "mods/dactyl-ports/main.js", "ports.js": "mods/dactyl-ports/ports.js" });

const kept = {};
const ran = [];
let answer = () => ({ code: 0, stdout: '{"forwards":[]}', stderr: "" });
globalThis.H = {
  shared: (k) => kept[k] ?? null, setShared: (k, v) => { kept[k] = v; },
  layoutOptions: () => ({ reduce_motion: "on" }), settings: () => ({}),
  spaces: () => [], panes: () => [], terminals: () => [], focused: () => null, props: () => ({}), checking: () => true,
  appHome: () => "/app", home: () => "/home/me", readTextFile: async (path) => (path.endsWith("/updater") ? "/share/clients/linux/setup/update.py" : null),
  hc: async () => ({ stdout: JSON.stringify({ machines: [{ name: "box", target: "me@box.example:2222" }, { name: "pi", target: "net:pi", network: true }, { name: "vm", via: "vm-shell" }] }) }),
  exec: async (command, args) => {
    if (command === "sh") return { code: 0, stdout: "LISTEN 0 0 127.0.0.1:5173 0.0.0.0:*\n", stderr: "" };
    ran.push([command, ...args]);
    return answer(args);
  },
};

const tasks = [];
const context = () => {
  let live = true;
  const use = () => { if (!live) throw new TypeError("cx is no longer valid"); };
  const cx = {
    notified: 0,
    notify() { use(); cx.notified++; },
    stop_propagation() {},
    bind_keys() {},
    focus_handle: () => ({ focus() {} }),
    spawn(fn) { use(); const own = context(); own.notify = () => own.notified++; tasks.push(Promise.resolve(fn(own)).then(() => own)); },
    end() { live = false; },
  };
  return cx;
};

const Ports = (await load("main.js")).default;

const ringed = new Ports();
ringed.init({}, context());
Object.assign(globalThis.H, { theme: () => ({ select: "#0055FF" }), settings: () => ({}) });
const row = (port) => ({ port, terminal: "t", reach: "loopback" });
const ring = () => {
  const found = [];
  const walk = (el) => { if (el?.calls?.some((c) => c[0] === "border_color" && c[1] === "#0055FF")) found.push(el.calls.find((c) => c[0] === "id")[1]); [el?.kids ?? []].flat(9).forEach(walk); };
  walk(ringed.render());
  return found;
};
ringed.rows = [row(5173)];
ring();
ringed.stops.step(1);
eq("tab goes to a port's button", ring(), ["pt-t-5173-open"]);
ringed.rows = [row(3000), row(5173)];
eq("and stays on it when a port appears above", [ring(), ringed.stops.at], [["pt-t-5173-open"], 2]);
ringed.rows = [row(3000)];
eq("the ring goes when its port does", [ring(), ringed.stops.at], [[], -1]);

const view = new Ports();
view.init({}, context());
const press = async (button) => {
  const cx = context();
  button.calls.find((c) => c[0] === "on_click")[1]({}, cx);
  cx.end();
  return Promise.all(tasks.splice(0));
};
let pressed;
view.button = (_t, id, _label, action) => ({ calls: [["on_click", (_e, cx) => action(cx)]], id, keep: (pressed ??= {})[id.split("-").pop()] = action });

const cli = ["python3", "/share/compat/rex-cli/dactyl"];
view.portRow({}, "nowhere", { port: 80, terminal: "t", reach: "any" }, []);
const failed = await press({ calls: [["on_click", (_e, cx) => pressed.fwd(cx)]] }).catch((e) => e);
check("forward redraws with its error", Array.isArray(failed) && failed[0].notified === 2 && view.failed.size === 1 && view.busy.size === 0);
eq("a machine that is not listed starts nothing", ran, []);

view.portRow({}, "box", { port: 5173, terminal: "t", reach: "any" }, []);
await press({ calls: [["on_click", (_e, cx) => pressed.fwd(cx)]] });
eq("forward asks the dactyl command for a free port here", ran[0], [...cli, "-S", "box", "forward", "new", "--detach", "--json", "-L", "5174:localhost:5173"]);
eq("and reads the list again", ran[1], [...cli, "forward", "ls", "--json"]);

ran.length = 0;
view.portRow({}, "box", { port: 5173, terminal: "t", reach: "any" }, []);
const one = pressed.fwd;
view.portRow({}, "box", { port: 5174, terminal: "t", reach: "any" }, []);
const two = pressed.fwd;
await press({ calls: [["on_click", (_e, cx) => { one(cx); two(cx); }]] });
eq("two at once get a port each", ran.filter((r) => r.includes("new")).map((r) => r.at(-1)).sort(), ["5174:localhost:5173", "5175:localhost:5174"]);
pressed.fwd = one;

answer = () => ({ code: 4, stdout: "", stderr: "rex: box: Host key verification failed. Connect to it once with ssh yourself and check its key\n" });
await press({ calls: [["on_click", (_e, cx) => pressed.fwd(cx)]] });
eq("ssh's reason is shown", view.failed.get("box:5173"), "box: Host key verification failed. Connect to it once with ssh yourself and check its key");

const space = { id: "s", active: true, machine: "box", tabs: [] };
globalThis.H.spaces = () => [space];
answer = () => ({ code: 0, stdout: '{"forwards":[]}', stderr: "" });
ran.length = 0;
view.farTaken = new Set([3000]);
view.input.set_value("3000");
view.sendRow({}, "box");
await press({ calls: [["on_click", (_e, cx) => pressed.go(cx)]] });
eq("send opens the next free port there", ran[0], [...cli, "-S", "box", "forward", "new", "--detach", "--json", "-R", "3001:localhost:3000"]);
check("and empties the field", view.input.value() === "" && view.sending === false && view.sendError === "");
view.input.set_value("3000");
await press({ calls: [["on_click", (_e, cx) => { pressed.go(cx); view.input.set_value("4000"); }]] });
eq("a port typed while the last one is on its way stays", view.input.value(), "4000");
ran.length = 0;
view.input.set_value("web");
await press({ calls: [["on_click", (_e, cx) => pressed.go(cx)]] });
check("text that is no port is refused", ran.length === 0 && view.sendError !== "");

globalThis.H.readTextFile = async (path) => (path.endsWith("/updater") ? "/share/clients/linux/setup/update.py" : path.endsWith("/core") ? "herdr" : path.endsWith("settings.json") ? '{"core":"/opt/core"}' : null);
await view.start("box", "-L", "1:localhost:2");
eq("the other core's machine goes by its address", ran[0].slice(2, 4), ["-S", "ssh://box.example:2222".replace("box", "me@box")]);
ran.length = 0;
await view.start("pi", "-L", "1:localhost:2");
eq("and its network machine by that core", ran[0].slice(0, 5), ["env", "REX_DCORE=/opt/core", ...cli, "-S"]);
eq("by name", ran[0][5], "net:pi");
check("a machine with a command of its own is refused", await view.start("vm", "-L", "1:localhost:2").then(() => false, (e) => /custom command/.test(e.message)));

const { parseForwards, endsOf, stateLine, typedPort } = await load("ports.js");
const list = parseForwards(JSON.stringify({ forwards: [
  { forward_id: "forward:1", state: "active", direction: "client -> server", listen: "127.0.0.1:5174", connect: "localhost:5173", machine: "box", target: "me@box.example:2222" },
  { forward_id: "forward:2", state: "away", direction: "server -> client", listen: "0.0.0.0:3001", connect: "localhost:3000", machine: "box", target: "me@box.example:2222", error: "Broken pipe", retry_ms: 9000 },
  { forward_id: "forward:3", state: "failed", direction: "client -> server", listen: "/tmp/a.sock", connect: "db.lan:5432", machine: "box", target: "x", error: "Host key verification failed." },
] }));
eq("a port of the machine leads from here to there", endsOf(list[0], "box"), { from: "localhost:5174", to: "box:5173" });
eq("a sent port leads from there to here", endsOf(list[1], "box"), { from: "box:3001", to: "localhost:3000" });
eq("a socket and another host", endsOf(list[2], "box"), { from: "/tmp/a.sock", to: "db.lan:5432" });
eq("a wide address is known", list.map((f) => f.reach), ["loopback", "any", ""]);
eq("it says that it is trying", stateLine(list[1], 1000), "Connection lost, trying again in 8 s. Broken pipe");
eq("and why it ended", stateLine(list[2], 0), "Host key verification failed.");
eq("an answer that is no list changes nothing", parseForwards("oops"), null);
eq("ports as they are typed", ["5173", "localhost:80", ":8080", "0", "70000", "-1", ""].map(typedPort), [5173, 80, 8080, null, null, null, null]);

view.forwards = list;
eq("a forward is known by its machine's address", view.nameOf(list[0]), "box");
const text = (el) => (typeof el === "string" ? el : Array.isArray(el) ? el.map(text).join(" ") : el?.kids ? text(el.kids) : "");
check("the port's own row shows where it is open", text(view.portRow({}, "box", { port: 5173, terminal: "t", reach: "any" }, list)).includes("localhost:5174"));
const elsewhere = parseForwards(JSON.stringify({ forwards: [
  { forward_id: "forward:4", state: "active", direction: "client -> server", listen: "127.0.0.1:6000", connect: "db.lan:5432", machine: "box", target: "me@box.example:2222" },
] }));
check("a port of another host behind the machine is not the machine's own", !text(view.portRow({}, "box", { port: 5432, terminal: "t", reach: "any" }, elsewhere)).includes("localhost:6000"));
globalThis.H.theme = () => ({});
const drawn = text(view.panel());
check("both ends are headed by where they are open", drawn.includes("Open on this computer") && drawn.includes("Open on box") && drawn.includes("all interfaces"), drawn);
const cut = (el) => [el].flat().flatMap((e) => (e?.calls?.some((c) => c[0] === "truncate") ? [text(e)] : e?.kids ? cut(e.kids) : []));
eq("only the machine's name is cut when there is no room, never a port", [list[0], list[1]].map((f) => cut(view.forwardRow({}, f))), [["box"], ["box"]]);

ran.length = 0;
view.forwardRow({}, list[2]);
answer = (args) => ({ code: 0, stdout: args.includes("ls") ? '{"forwards":[]}' : "", stderr: "" });
const dropped = await press({ calls: [["on_click", (_e, cx) => pressed.stop(cx)]] }).catch((e) => e);
check("dismiss removes it and redraws", Array.isArray(dropped) && dropped[0].notified === 2 && view.forwards.length === 0);
eq("through the dactyl command", ran[0], [...cli, "forward", "close", "forward:3"]);

ran.length = 0;
kept["dactyl.ports.forwards"] = [{ pid: 1, at: 1, local: 4000, machine: "box", remote: 80, state: "active", start: "", log: "/none" },
  { pid: 2, at: 1, local: 4001, machine: "box", remote: 81, state: "ended", start: "", log: "/none" }];
await view.takeOver();
eq("a forward of an earlier version goes on under the command", ran.filter((r) => r.includes("new")).map((r) => r.at(-1)), ["4000:localhost:80"]);
check("once", kept["dactyl.ports.forwards"] === null);

finish();
