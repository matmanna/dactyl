// run: node clients/linux/tools/test-projects.mjs
// sessions in git worktrees under their repository's session in the sidebar
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { eq, finish, fakeHost } from "./harness.mjs";

const root = realpathSync(mkdtempSync(join(tmpdir(), "dactyl-projects-")));
process.on("exit", () => rmSync(root, { recursive: true, force: true }));
const git = (cwd, ...args) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C", cwd, ...args], { stdio: "pipe", env: { ...process.env, GIT_CONFIG_GLOBAL: "/dev/null", GIT_CONFIG_NOSYSTEM: "1" } });
const made = (name) => { mkdirSync(join(root, name), { recursive: true }); return join(root, name); };
const repo = (name) => { const at = made(name); git(at, "init", "-q"); git(at, "commit", "-q", "--allow-empty", "-m", "one"); return at; };
const tree = (main, at, branch) => { git(main, "worktree", "add", "-q", "-b", branch, join(root, at)); return join(root, at); };

const shop = repo("shop");
const cards = tree(shop, "shop.worktrees/gift-cards", "gift-cards");
const tax = tree(shop, "elsewhere/anything", "tax");
const inside = tree(shop, "shop/nested", "inside");
const api = repo("api");
const auth = tree(api, "far/auth", "auth");
const docs = repo("docs");
const lib = repo("lib");
git(docs, "-c", "protocol.file.allow=always", "submodule", "add", "-q", lib, "vendor");
const plain = made("notes/deep");
made("shop/src");

const files = new Map([["/app/dactyl/groups.json", null], ["/app/dactyl/projects.json", null]]);
const app = { shared: {}, ran: [], open: [], panes: [], spaces: [] };
const readTextFile = async (path) => {
  if (path.startsWith("/app/")) return files.get(path) ?? null;
  try { return readFileSync(path, "utf8"); } catch (e) { if (e.code === "ENOENT") return null; throw e; }
};
const tab = (id) => ({ id, name: "1", active: true });
const session = (id, folder, extra = {}) => ({ id, name: id, folder, branch: null, active: false, tabs: [tab(`t-${id}`)], ...extra });
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces: () => app.spaces.map((s, i) => ({ ...s, index: i + 1 })), panes: () => app.panes, terminals: () => [], focused: () => null, layout: () => null,
  settings: () => ({}), shared: (k) => app.shared[k] ?? null, setShared: (k, v) => { app.shared[k] = v; }, checking: () => false, appHome: () => "/app", home: () => root,
  props: () => ({}), theme: () => ({ needs: "#ff0000", blocked: "#ff0000" }), run: (...a) => app.ran.push(a), openOverlay: (o) => { app.open.push(o); return "o1"; }, closeOverlay() {}, notify() {},
  readTextFile, writeTextFile: async (path, text) => { files.set(path, text); },
  exec: async () => ({ code: 1, stdout: "", stderr: "" }), layoutOptions: () => ({ reduce_motion: "on" }), keys: () => [], layouts: () => [], commands: () => [], telemetry: () => null, themes: () => [], agents: () => app.agents ?? [], machines: () => [],
  window: () => ({ visible: true, active: true, platform: "linux" }), updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};

const load = fakeHost({ "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });
const { repositoryOf } = await load("dactyl-projects.js");
const at = async (folder) => { const r = await repositoryOf(folder); return r && [r.name, r.linked]; };
eq("a repository, from a folder inside it", await at(join(shop, "src")), ["shop", false]);
eq("a worktree beside it", await at(cards), ["shop", true]);
eq("one in a folder that says nothing of it", await at(tax), ["shop", true]);
eq("one inside the repository's folder", await at(inside), ["shop", true]);
eq("they are all one repository", new Set(await Promise.all([shop, cards, tax, inside].map(async (f) => (await repositoryOf(f)).key))).size, 1);
eq("a submodule is not a worktree", await at(join(docs, "vendor")), ["vendor", false]);
eq("no repository, and no folder", [await at(plain), await at(join(root, "gone/away"))], [null, null]);

const pending = [];
const cx = { bind_keys() {}, new: (View, props) => ({ View, props }), focus_handle: () => ({ focus() {} }), notify() {}, spawn: (f) => { pending.push(f(cx)); }, sleep: () => new Promise(() => {}), timer: { after() {}, every() {} }, stop_propagation() {} };
const settle = async () => { for (let i = 0; i < 4; i++) { await new Promise((r) => setTimeout(r, 30)); } };
const all = (node) => (node?.calls ? [node, ...node.kids.flatMap(all)] : []);
const calls = (node, name) => node.calls.filter(([n]) => n === name).map((c) => c[1]);
const { default: Sidebar } = await load("sidebar.js");
const side = new Sidebar();

const put = (list) => {
  app.spaces = list.map(([id, folder, extra]) => session(id, folder, extra));
  app.panes = list.map(([id, folder]) => ({ pane: `p-${id}`, tab: `t-${id}`, cwd: folder, program: {} }));
};
put([["cards", cards], ["notes", plain], ["shop", shop], ["auth", auth], ["tax", tax], ["shop two", join(shop, "src")]]);
side.init({}, cx);
const draw = async () => { side.render(cx); await settle(); return side.render(cx); };
const drawn = (body) => all(body).flatMap((n) => {
  const id = String(calls(n, "id")[0] ?? "");
  if (id.startsWith("repo-")) return [`[${all(n).flatMap((k) => k.kids).find((k) => typeof k === "string")}]`];
  if (id.startsWith("space-")) return [`${calls(n, "pl").length ? "  " : ""}${id.slice(6)}`];
  return [];
});
const named = (body, id) => all(body).find((n) => calls(n, "id")[0] === id);
let body = await draw();
eq("worktrees follow the first session of their repository", drawn(body), ["notes", "shop", "  cards", "  tax", "[api]", "  auth", "shop two"]);

app.panes.find((p) => p.pane === "p-notes").cwd = tax;
body = await draw();
eq("a terminal that goes into a worktree does not move its session", drawn(body)[0], "notes");
app.panes.find((p) => p.pane === "p-notes").cwd = plain;

const click = (id) => named(body, id).calls.find(([n]) => n === "on_click")[1]({}, cx);
app.agents = [{ space: "tax", tab: "t-tax", status: "blocked", report: null, program: {} }];
click("worktrees-shop"); await settle(); body = await draw();
eq("a hidden project keeps only its repository's session", drawn(body), ["notes", "shop", "[api]", "  auth", "shop two"]);
eq("and its row shows how many and what they are doing", all(named(body, "worktrees-shop")).flatMap((n) => n.kids).filter((k) => typeof k === "string" || k.calls.some(([c]) => c === "bg")).length, 2);
eq("which is kept", Object.keys(JSON.parse(files.get("/app/dactyl/projects.json")).shut).length, 1);
app.spaces.find((s) => s.id === "tax").active = true;
body = await draw();
eq("the bar takes over the tabs of a shown session that is hidden", app.shared["dactyl.sidebar.unlisted"], "tax");
app.spaces.find((s) => s.id === "tax").active = false;
click("worktrees-shop"); app.agents = []; await settle(); body = await draw();
const heading = all(body).find((n) => String(calls(n, "id")[0]).startsWith("repo-"));
heading.calls.find(([n]) => n === "on_click")[1]({}, cx); await settle(); body = await draw();
eq("a heading hides its worktrees", drawn(body), ["notes", "shop", "  cards", "  tax", "[api]", "shop two"]);
all(body).find((n) => String(calls(n, "id")[0]).startsWith("repo-")).calls.find(([n]) => n === "on_click")[1]({}, cx); await settle(); body = await draw();

const ids = () => app.spaces.map((s) => s.id);
const drag = async (from, to) => {
  const row = (id) => named(body, `space-${id}`);
  app.ran = [];
  row(from).calls.find(([n, way]) => n === "on_mouse_down" && way === "left")[2]({ position: { x: 0, y: 0 } }, cx);
  row(to).calls.find(([n]) => n === "on_mouse_move")[1]({ pressed_button: "left" }, cx);
  row(to).calls.find(([n, way]) => n === "on_mouse_up" && way === "left")[2]({}, cx);
  await settle(); body = await draw();
};
const apart = () => Object.keys(JSON.parse(files.get("/app/dactyl/projects.json")).apart);
await drag("cards", "tax");
eq("a worktree dragged onto another of its project stays in it", [app.ran, apart()], [[["space.move", { id: "cards", index: ids().indexOf("tax") + 1 }]], []]);
await drag("cards", "notes");
eq("dragged outside its project it stays out", [apart(), drawn(body)], [["cards"], ["cards", "notes", "shop", "  tax", "[api]", "  auth", "shop two"]]);
await drag("notes", "tax");
eq("another session lands beside the whole project", app.ran, [["space.move", { id: "notes", index: ids().indexOf("shop") + 1 }]]);
await drag("cards", "shop");
eq("dragged back onto it, it is in it again", [apart(), drawn(body).slice(0, 4)], [[], ["notes", "shop", "  cards", "  tax"]]);

const menu = (id) => { app.open = []; named(body, `space-${id}`).calls.find(([n, way]) => n === "on_mouse_down" && way === "right")[2](); return app.open[0].props.target; };
eq("the menu is told where a worktree is", [menu("cards").project, menu("shop").project, menu("notes").project], ["in", undefined, undefined]);
files.set("/app/dactyl/projects.json", JSON.stringify({ apart: { cards: true }, shut: {} }));
app.shared["dactyl.projects.rev"] = 2;
body = await draw(); body = await draw();
eq("and one taken out from the menu shows at the top level", [drawn(body)[0], menu("cards").project], ["cards", "out"]);
files.set("/app/dactyl/projects.json", null);
app.shared["dactyl.projects.rev"] = 3;
await draw();

const groups = (of) => { files.set("/app/dactyl/groups.json", JSON.stringify({ list: [{ id: "w", name: "Work" }], of })); app.shared["dactyl.groups.rev"] = JSON.stringify(of); };
groups({ shop: "w" });
body = await draw(); body = await draw();
eq("a worktree with no group of its own goes where its repository is", drawn(body), ["shop", "  cards", "  tax", "notes", "[api]", "  auth", "shop two"]);
groups({ tax: "w" });
body = await draw(); body = await draw();
eq("its own group wins", drawn(body), ["[shop]", "  tax", "notes", "shop", "  cards", "[api]", "  auth", "shop two"]);
groups({});
body = await draw();

side.filtering = true; side.filter.set_value("auth");
body = side.render(cx);
eq("the filter finds a worktree and says whose it is", drawn(body), ["[api]", "  auth"]);
side.filter.set_value("api");
eq("and finds them by the repository's name", drawn(side.render(cx)), ["[api]", "  auth"]);
side.filtering = false;

put([["a", cards, { machine: "box" }], ["b", shop, { machine: "box" }]]);
body = await draw();
eq("another machine's sessions stay as they were", drawn(body), ["a", "b"]);

finish();
