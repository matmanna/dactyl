// run: node clients/linux/tools/test-toast.mjs
// what a notification in the window shows, and what its parts do when clicked
import { readFileSync, readdirSync } from "node:fs";
import { fakeHost, check, ratio, finish } from "./harness.mjs";

const load = fakeHost({ "toast.js": "mods/dactyl-toast/main.js" });
const world = { props: {}, agents: [], terminals: [], spaces: [], panes: [], ran: [], closed: 0, shut: [], notify: {}, sent: 0, command: null, theme: {} };
globalThis.H = {
  props: () => world.props, agents: () => world.agents, terminals: () => world.terminals, spaces: () => world.spaces, panes: () => world.panes,
  run: (...a) => world.ran.push(a), closeOverlay: (id) => { world.closed++; world.shut.push(id); }, theme: () => world.theme, window: () => ({ active: true, visible: true }),
  exec: async () => { world.sent++; return { code: 0, stdout: "", stderr: "" }; }, appHome: () => "/a", home: () => "/h", checking: () => false,
  nextCommand: () => new Promise((done) => { world.command = done; }), shared: (k) => (k === "dactyl.notify" ? world.notify : undefined), setShared() {},
  settings: () => ({}), layout: () => ({}), layoutOptions: () => ({}), readTextFile: async () => null,
};
const { default: Toast } = await load("toast.js");
const colors = JSON.parse(readFileSync(new URL("../theme/dactyl.json", import.meta.url))).colors;
world.theme = colors;

const all = (el) => [el, ...(el.kids ?? []).filter((k) => k?.calls).flatMap(all)];
const text = (el) => all(el).flatMap((e) => e.kids.filter((k) => typeof k === "string"));
const id = (el, name) => all(el).find((e) => e.calls.some(([n, v]) => n === "id" && v === name));
const click = (el, cx = {}) => el.calls.find(([n]) => n === "on_click")[1]({}, { stop_propagation() {}, notify() {}, write_to_clipboard: (s) => { world.copied = s; }, ...cx });
const marks = (el) => all(el).filter((e) => e.kind === "svg" && !String(e.args[0]).endsWith("/x.svg")).map((e) => String(e.args[0]).split("/").pop());
let last = null;
const show = (props, beside = false) => {
  if (!beside) last?.close();
  Object.assign(world, { props: { overlay: "o1", ...props }, ran: [], closed: 0, copied: null });
  // the window keeps a report for 150 ms
  Date.now = ((at) => () => at)(Date.now() + 1000);
  const view = last = new Toast();
  const tasks = [];
  view.init({}, { spawn: (f) => tasks.push(f({})), timer: {} });
  return { view, draw: () => view.render({ timer: {} }) };
};
const agent = (status, report, tab = { id: "b", name: "Tax helper", named: true }) => {
  world.agents = [{ address: "t1", space: "s1", space_name: "storefront", tab: tab.id, status, program: { key: "claude", name: "Claude Code", agent: true } }];
  world.spaces = [{ id: "s1", tabs: [{ id: "a", name: "server", named: true }, tab] }];
  world.panes = [{ terminal: "t1", pane: "p1", program: world.agents[0].program }];
  world.terminals = [{ address: "t1", report }];
  return show({ title: "Claude Code", level: status === "done" ? "info" : "error", action: { name: "agent.focus", args: { terminal: "t1" } } }).draw();
};

let el = agent("done", { state: "done", msg: "Moved the tax helper\nand more" });
check("a finished agent: tab, what happened, project, its first line", text(el).join("|") === "Tax helper|Finished|storefront|Moved the tax helper", text(el));
check("with a check", marks(el).join() === "done.svg", marks(el));
click(id(el, "dactyl-toast"));
check("a click goes there and closes it", world.ran[0]?.[0] === "agent.focus" && world.ran[0][1].terminal === "t1" && world.closed === 1, world.ran);

el = agent("done", { state: "done" });
check("one that said nothing has no third line", text(el).join("|") === "Tax helper|Finished|storefront", text(el));

el = agent("blocked", { state: "blocked", kind: "permission", msg: "Run npm test?" });
check("one that waits says for what", text(el).join("|") === "Tax helper|Needs permission|storefront|Run npm test?", text(el));
check("with a mark of another shape", marks(el).join() === "blocked.svg", marks(el));
el = agent("blocked", { state: "error", msg: "No network" });
check("one that failed says so", text(el).join("|") === "Tax helper|Failed|storefront|No network" && marks(el).join() === "failed.svg", text(el));
el = agent("done", { state: "done" }, { id: "b", name: "storefront", named: true });
check("a tab named like its project says it once", text(el).join("|") === "storefront|Finished", text(el));

click(id(el, "toast-close"));
check("the close button closes it and goes nowhere", world.closed === 1 && !world.ran.length);
check("and is there before the pointer is", !id(el, "toast-close").calls.some(([n]) => n === "invisible"));

let toast = show({ title: "Not saved", body: "Permission denied", level: "error" });
el = toast.draw();
check("an error with nowhere to go has a Copy button", text(el).join("|") === "Not saved|Permission denied|Copy" && marks(el).join() === "failed.svg", text(el));
click(id(el, "toast-copy"));
check("it copies the message and stays", world.copied === "Permission denied" && world.closed === 0 && text(toast.draw()).includes("Copied"));
el = show({ title: "buildbox", body: "buildbox needs login; run hc machine login buildbox", level: "warning" }).draw();
click(id(el, "toast-copy"));
check("a machine login copies its command", world.copied === "hc machine login buildbox", world.copied);
el = show({ title: "Saved", body: "3 files", level: "info" }).draw();
check("a plain message has no mark and no button", text(el).join("|") === "Saved|3 files" && !marks(el).length && !id(el, "toast-copy"), text(el));

toast = show({ title: "Saved", level: "info" });
world.command("other");
await null; await null; await null;
check("another key leaves it", world.closed === 0);
world.command("dismiss");
await null; await null; await null;
check("the dismiss key closes it", world.closed === 1, world.closed);
world.notify = { done: false };
show({ title: "Claude Code", level: "info", action: { name: "agent.focus", args: { terminal: "t1" } } });
check("a notice that is turned off closes at once", world.closed === 1);
check("and nothing went to the desktop", world.sent === 0);

// several at once
world.notify = {};
world.terminals = [];
const post = (overlay, level, terminal) => {
  world.shut = [];
  show({ overlay, title: overlay, level, ...(terminal && { action: { name: "agent.focus", args: { terminal } } }) }, true);
  return world.shut.join();
};
last.close();
const quiet = [post("a", "info"), post("b", "error", "t1")].join("");
check("a newer notice about an agent takes the older one's place", quiet === "" && post("c", "info", "t1") === "b", world.shut);
post("d", "error", "t2");
check("the fourth closes the oldest", post("e", "error", "t3") === "a", world.shut);
check("one that only tells goes before one that waits", post("f", "error", "t4") === "c" && post("g", "info") === "d", world.shut);
check("also when it is newer", post("h", "error", "t5") === "g", world.shut);
last.close();
check("one whose time is over makes room by itself", post("i", "info") === "", world.shut);

// a see-through theme is measured over black and over white
const rgba = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)).concat(h.length > 7 ? parseInt(h.slice(7, 9), 16) / 255 : 1);
const over = (top, under) => { const [r, g, b, a] = rgba(top); return [r, g, b].map((v, i) => v * a + under[i] * (1 - a)); };
const { onPopover } = await load("dactyl-look.js");
const dir = new URL("../theme/", import.meta.url);
const low = [];
for (const f of readdirSync(dir).filter((x) => x.endsWith(".json"))) {
  const t = onPopover(JSON.parse(readFileSync(new URL(f, dir))).colors);
  for (const behind of [[0, 0, 0], [255, 255, 255]]) {
    const card = over(t.popover, over(t.chrome, behind));
    for (const [where, ground] of [["card", card], ["hovered card", over(t.hover, card)]]) {
      for (const [token, least] of [["foreground", 4.5], ["muted", 4.5], ["needs", 3], ["failed", 3], ["done", 3], ["dim", 3]]) {
        const r = ratio(over(t[token], ground), ground);
        if (r < least) low.push(`${f} ${token} on ${where} ${r.toFixed(2)}`);
      }
    }
  }
}
check("text and marks can be read in every theme", !low.length, low);
finish();
