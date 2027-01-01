// the real top bar and sidebar on stand-ins for herdr-app, with two sessions, for tests that read what was drawn and press it
import { fakeClock, fakeHost } from "./harness.mjs";

const theme = { chrome: "#101010", raised: "#202020", hover: "#303030", selected: "#404040", background: "#000000", popover: "#181818", foreground: "#ffffff", muted: "#999999", dim: "#777777", needs: "#ff7a59", failed: "#f2615a", done: "#6fcf97", accent: "#2f6fd6", border: "#333333" };
const shell = { key: "shell", name: "Shell", shell: true };
export const tab = (id, index) => ({ id, index, name: id, active: index === 0 });

export const world = {
  options: { reduce_motion: "on" }, shared: {}, agents: [], machines: [], keys: [], ran: [], opened: [],
  layout: { children: [{ id: "sidebar", size: { px: 272 } }, { id: "work" }] },
  spaces: [
    { id: "s1", name: "shop", active: true, index: 0, folder: "/h/shop", tabs: [tab("one", 0), tab("two", 1)] },
    { id: "s2", name: "blog", active: false, index: 1, folder: "/h/blog", tabs: [tab("three", 0)] },
  ],
  panes: ["one", "two", "three"].map((id) => ({ pane: `p-${id}`, tab: id, terminal: `t-${id}`, program: shell, focused: id === "one" })),
  terminals: ["one", "two", "three"].map((id) => ({ address: `t-${id}`, state: "live", program: shell })),
};
globalThis.H = {
  theme: () => theme, layoutOptions: () => world.options, layout: () => world.layout, layouts: () => [], settings: () => ({}), themes: () => [],
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; }, keys: () => world.keys,
  spaces: () => world.spaces, panes: () => world.panes, agents: () => world.agents, terminals: () => world.terminals, machines: () => world.machines,
  focused: () => world.focused ?? null, window: () => ({ visible: true, active: true, platform: "linux", buttons: false, ...world.window }), checking: () => Boolean(world.checking),
  home: () => "/h", appHome: () => "/a", props: () => world.props ?? {}, updates: () => null,
  nextCommand: () => new Promise(() => {}), exec: async () => ({ code: 1, stdout: "", stderr: "" }), readTextFile: async () => null, writeTextFile: async () => {},
  run: (...a) => { world.ran.push(a); }, openOverlay: (o) => { world.opened.push(o); return ""; }, closeOverlay() {}, notify() {}, fetch: async () => null, setWindowTitle() {},
};

export const clock = fakeClock();
export const cx = { notify() {}, stop_propagation() {}, propagate() {}, bind_keys() {}, spawn() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }), timer: { after: clock.after, every() {} } };
export const load = fakeHost({
  "topbar.js": "mods/dactyl-topbar/main.js", "names.js": "mods/dactyl-topbar/names.js", "sidebar.js": "mods/dactyl-studio-sidebar/main.js",
  "header.js": "mods/dactyl-pane-header/main.js",
});
export async function draw(file) {
  const view = new (await load(file)).default();
  view.init({}, cx);
  return () => view.render(cx);
}

export const walk = (node, seen = []) => {
  if (!node || typeof node !== "object") return seen;
  seen.push(node);
  for (const k of node.kids ?? []) walk(k, seen);
  return seen;
};
export const calls = (node, name) => (node?.calls ?? []).filter((c) => c[0] === name).map((c) => c.slice(1));
export const last = (node, name) => calls(node, name).at(-1)?.[0];
export const byId = (tree, id) => walk(tree).find((n) => last(n, "id") === id);
export const said = (tree) => walk(tree).flatMap((n) => (n.kids ?? []).filter((k) => typeof k === "string"));

// fire(node, "on_click", event) or fire(node, "on_mouse_down", "middle", event)
export function fire(node, name, ...rest) {
  const event = typeof rest.at(-1) === "object" ? rest.pop() : { click_count: 1, position: { x: 0, y: 0 } };
  for (const args of calls(node, name)) if (!rest.length || args[0] === rest[0]) args.at(-1)(event, cx);
}
export const ran = () => world.ran.splice(0).map(([name, args]) => `${name} ${args?.id ?? args?.name ?? ""}`.trim());
