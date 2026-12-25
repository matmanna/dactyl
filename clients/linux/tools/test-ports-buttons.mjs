// run: node clients/linux/tools/test-ports-buttons.mjs
// presses forward and stop with a cx that stops working once its call returns, as in the app
import { check, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "main.js": "mods/dactyl-ports/main.js", "ports.js": "mods/dactyl-ports/ports.js" });

const kept = { "dactyl.ports.forwards": [] };
globalThis.H = {
  shared: (k) => kept[k] ?? null, setShared: (k, v) => { kept[k] = v; },
  layoutOptions: () => ({ reduce_motion: "on" }),
  spaces: () => [], panes: () => [], terminals: () => [], focused: () => null, props: () => ({}), checking: () => true,
  hc: async () => ({ stdout: '{"machines":[]}' }), exec: async () => ({ code: 0, stdout: "", stderr: "" }),
};

const tasks = [];
const context = () => {
  let live = true;
  const use = () => { if (!live) throw new TypeError("cx is no longer valid"); };
  const cx = {
    notified: 0,
    notify() { use(); cx.notified++; },
    stop_propagation() {},
    spawn(fn) { use(); const own = context(); own.notify = () => own.notified++; tasks.push(Promise.resolve(fn(own)).then(() => own)); },
    end() { live = false; },
  };
  return cx;
};

const Ports = (await load("main.js")).default;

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

view.portRow({}, "box", { port: 80, terminal: "t", reach: "any" }, []);
const failed = await press({ calls: [["on_click", (_e, cx) => pressed.fwd(cx)]] }).catch((e) => e);
check("forward redraws with its error", Array.isArray(failed) && failed[0].notified === 2 && view.failed.size === 1 && view.busy.size === 0);

const record = { pid: 1, at: 1, local: 4000, machine: "box", remote: 80, state: "ended", start: "", log: "/none" };
kept["dactyl.ports.forwards"] = [record];
view.forwardRow({}, record);
const dropped = await press({ calls: [["on_click", (_e, cx) => pressed.rm(cx)]] }).catch((e) => e);
check("dismiss removes it and redraws", Array.isArray(dropped) && dropped[0].notified === 1 && kept["dactyl.ports.forwards"].length === 0);

finish();
