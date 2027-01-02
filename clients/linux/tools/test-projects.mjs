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
  props: () => app.props ?? {}, theme: () => ({ needs: "#ff0000", blocked: "#ff0000" }), run: (name, args) => {
    app.ran.push([name, args]);
    // taken out, then put at the place counted from 1
    if (name === "space.move") {
      const from = app.spaces.findIndex((s) => s.id === args.id);
      app.spaces.splice(args.index - 1, 0, ...app.spaces.splice(from, 1));
    }
  }, openOverlay: (o) => { app.open.push(o); return "o1"; }, closeOverlay() {}, notify() {},
  readTextFile, writeTextFile: async (path, text) => { files.set(path, text); },
  exec: async (cmd, args, options) => {
    try { return { code: 0, stdout: execFileSync(cmd, args, { ...options, stdio: "pipe" }).toString(), stderr: "" }; } catch { return { code: 1, stdout: "", stderr: "" }; }
  }, layoutOptions: () => ({ reduce_motion: "on" }), keys: () => [], layouts: () => [], commands: () => [], telemetry: () => null, themes: () => [], agents: () => app.agents ?? [], machines: () => app.machines ?? [],
  window: () => ({ visible: true, active: true, platform: "linux" }), updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};

const load = fakeHost({ "sidebar.js": "mods/dactyl-studio-sidebar/main.js", "menu.js": "mods/dactyl-menu/main.js" });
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
const file = (name) => JSON.parse(files.get(`/app/dactyl/${name}.json`) ?? "null");
const apart = () => Object.keys(file("projects")?.apart ?? {});
const row = (id) => named(body, `space-${id}`);
// where the line is: the row or heading it is drawn around, and at which edge
const line = () => all(body).filter((n) => n.kids.some((k) => k.calls && calls(k, "id")[0] === "drop-line")).map((n) => {
  const bar = n.kids.find((k) => k.calls && calls(k, "id")[0] === "drop-line");
  const head = all(n).find((k) => String(calls(k, "id")[0]).startsWith("repo-"));
  const id = head ? `[${all(head).flatMap((k) => k.kids).find((k) => typeof k === "string")}]` : String(calls(n, "id")[0]).replace("session-", "");
  return `${id} ${calls(bar, "bottom").length ? "bottom" : "top"}`;
})[0] ?? null;
const drag = async (from, to) => {
  app.ran = [];
  row(from).calls.find(([n, way]) => n === "on_mouse_down" && way === "left")[2]({ position: { x: 0, y: 0 } }, cx);
  row(to).calls.find(([n]) => n === "on_mouse_move")[1]({ pressed_button: "left" }, cx);
  body = side.render(cx);
  const shown = line();
  row(to).calls.find(([n, way]) => n === "on_mouse_up" && way === "left")[2]({}, cx);
  await settle(); body = await draw();
  return shown;
};
const start = async (list, { groups: g, projects } = {}) => {
  files.set("/app/dactyl/groups.json", g ? JSON.stringify(g) : null);
  files.set("/app/dactyl/projects.json", projects ? JSON.stringify(projects) : null);
  app.shared["dactyl.groups.rev"] = (app.shared["dactyl.groups.rev"] ?? 0) + "x";
  app.shared["dactyl.projects.rev"] = (app.shared["dactyl.projects.rev"] ?? 0) + "x";
  put(list);
  body = await draw(); body = await draw();
};
const two = () => [["shop", shop], ["cards", cards], ["docs", docs], ["tax", tax], ["notes", plain]];
const shown = ["shop", "  cards", "  tax", "docs", "notes"];

await start(two());
eq("a worktree dragged onto another of its project stays in it", [await drag("cards", "tax"), drawn(body), apart()], ["tax bottom", ["shop", "  tax", "  cards", "docs", "notes"], []]);
await start(two());
eq("dragged down and outside, the line is where it lands", [await drag("cards", "docs"), drawn(body), apart()], ["docs bottom", ["shop", "  tax", "docs", "cards", "notes"], ["cards"]]);
eq("dragged back onto the repository's session, it is its last", [await drag("cards", "shop"), drawn(body), apart()], ["tax bottom", ["shop", "  tax", "  cards", "docs", "notes"], []]);
await start(two());
eq("onto a nested row from below, the line is above the project", [await drag("notes", "tax"), drawn(body)], ["shop top", ["notes", "shop", "  cards", "  tax", "docs"]]);
await start(two());
eq("the project goes below a row, and that row back below the project's last", [await drag("shop", "docs"), await drag("docs", "shop"), drawn(body)], ["docs bottom", "tax bottom", ["shop", "  cards", "  tax", "docs", "notes"]]);
await start([["notes", plain], ["shop", shop], ["cards", cards], ["docs", docs]]);
eq("and on a nested row below", [await drag("notes", "cards"), drawn(body)], ["cards bottom", ["shop", "  cards", "notes", "docs"]]);
await start(two());
eq("the repository's session on its own worktree does nothing", [await drag("shop", "tax"), app.ran, drawn(body)], [null, [], shown]);
eq("nor a worktree on its repository's session", [await drag("tax", "shop"), app.ran], [null, []]);
await start([...two(), ["other", join(shop, "src")]]);
eq("a second session of the repository takes a worktree as any other row does", [await drag("cards", "other"), drawn(body), apart()], ["other bottom", ["shop", "  tax", "docs", "notes", "other", "cards"], ["cards"]]);
await start([["shop", shop], ["cards", cards], ["notes", plain], ["other", join(shop, "src")]]);
eq("the repository's session is not let go below a second one", [await drag("shop", "other"), app.ran], [null, []]);

// no session of the repository: the first worktree holds the heading's place
const headed = () => [["rates", auth], ["docs", docs], ["cards", cards], ["notes", plain]];
const more = tree(api, "far/sso", "sso");
await start([["auth", auth], ["docs", docs], ["sso", more], ["notes", plain]]);
eq("the first under a heading goes down without moving the heading", [await drag("auth", "sso"), drawn(body)], ["sso bottom", ["[api]", "  sso", "  auth", "docs", "notes"]]);
await start([["auth", auth], ["docs", docs], ["sso", more], ["notes", plain]]);
eq("and taken out, the heading stays where it was", [await drag("auth", "docs"), drawn(body)], ["docs bottom", ["[api]", "  sso", "docs", "auth", "notes"]]);
eq("back onto one under the heading", [await drag("auth", "sso"), apart(), drawn(body)], ["sso top", [], ["[api]", "  auth", "  sso", "docs", "notes"]]);
await start([["docs", docs], ["auth", auth], ["sso", more]]);
eq("a row from above is drawn below the heading's last", [await drag("docs", "auth"), drawn(body)], ["sso bottom", ["[api]", "  auth", "  sso", "docs"]]);
eq("and from below above the heading", [await drag("docs", "sso"), drawn(body)], ["[api] top", ["docs", "[api]", "  auth", "  sso"]]);
app.ran = [];
const head = () => all(body).find((n) => String(calls(n, "id")[0]).startsWith("repo-"));
row("docs").calls.find(([n, way]) => n === "on_mouse_down" && way === "left")[2]({ position: { x: 0, y: 0 } }, cx);
row("sso").calls.find(([n]) => n === "on_mouse_move")[1]({ pressed_button: "left" }, cx);
head().calls.find(([n]) => n === "on_mouse_move")[1]({ pressed_button: "left" }, cx);
body = side.render(cx);
eq("a heading takes nothing and leaves no line behind", line(), null);
side.letGo(cx);

const work = { list: [{ id: "w", name: "Work" }], of: { shop: "w" } };
await start(two(), { groups: work });
eq("a worktree with no group follows its repository's", drawn(body), ["shop", "  cards", "  tax", "docs", "notes"]);
eq("which is kept", Object.values(file("projects").home).map((h) => h.group), ["w"]);
app.spaces = app.spaces.filter((s) => s.id !== "shop");
body = await draw(); body = await draw();
const grouped = () => all(body).flatMap((n) => { const id = String(calls(n, "id")[0] ?? ""); return id === "-group-w" ? ["Work"] : id.startsWith("repo-") ? ["[shop]"] : id.startsWith("space-") ? [id.slice(6)] : []; });
eq("closing that session leaves them in the group, under a heading", grouped(), ["Work", "[shop]", "cards", "tax", "docs", "notes"]);
app.spaces.push(session("again", shop)); app.panes.push({ pane: "p-again", tab: "t-again", cwd: shop, program: {} });
body = await draw(); body = await draw();
eq("and another session of the repository does not take them out", grouped(), ["Work", "[shop]", "cards", "tax", "docs", "notes", "again"]);
await start(two(), { groups: work });
files.set("/app/dactyl/groups.json", JSON.stringify({ ...work, of: {} }));
app.shared["dactyl.groups.rev"] += "y";
body = await draw(); body = await draw(); body = await draw();
eq("taken out of the group by the person, they go with it", [grouped(), file("projects").home], [["shop", "cards", "tax", "docs", "notes"], {}]);

// the shown session is a hidden worktree
await start(two());
app.spaces.find((s) => s.id === "tax").active = true;
click("worktrees-shop"); await settle(); body = await draw();
eq("its repository's row looks selected", [calls(row("shop"), "bg").length, calls(row("docs"), "bg").length], [1, 0]);
await start([["auth", auth], ["sso", more, { active: true }]]);
head().calls.find(([n]) => n === "on_click")[1]({}, cx); await settle(); body = await draw();
eq("or the heading", calls(head(), "bg").length, 1);

// the menu
const { default: Menu } = await load("menu.js");
const facts = (id) => { app.open = []; row(id).calls.find(([n, way]) => n === "on_mouse_down" && way === "right")[2](); return app.open[0].props.target; };
const items = async (id) => {
  app.props = { kind: "space", target: facts(id) };
  const m = new Menu();
  m.init(app.props, { ...cx, new: () => ({}), spawn: (f) => { pending.push(f(cx)); } });
  await settle();
  return m.items();
};
const labels = async (id) => (await items(id)).map((i) => i.label).filter((l) => /group|project|^Move to/.test(l));
const pick = async (id, label) => { app.ran = []; await (await items(id)).find((i) => i.label === label).work(); await settle(); app.shared["dactyl.groups.rev"] += "z"; app.shared["dactyl.projects.rev"] += "z"; body = await draw(); body = await draw(); };
await start(two(), { groups: work });
eq("a following worktree is offered its group's removal, not a move into it", await labels("cards"), ["Move to new group", "Remove from group", "Move out of project"]);
await pick("cards", "Move out of project");
eq("moved out, it lands right after the project and keeps the group", [grouped(), file("groups").of.cards, apart()], [["Work", "shop", "tax", "cards", "docs", "notes"], "w", ["cards"]]);
await start(two(), { groups: work });
await pick("tax", "Remove from group");
eq("removed from the group it only followed, it stays out of it", [file("groups").of.tax, grouped()], ["none", ["Work", "shop", "cards", "docs", "[shop]", "tax", "notes"]]);

// closed sessions in the file
app.machines = [{ name: null, layout: "loading" }];
await start(two(), { projects: { apart: { gone: true, cards: true } } });
click("worktrees-shop"); await settle(); body = await draw();
eq("while the list is loading, nothing is forgotten", apart(), ["gone", "cards"]);
app.machines = [{ name: null, layout: "ready" }];
click("worktrees-shop"); await settle(); body = await draw();
eq("a closed session is forgotten at the next write", apart(), ["cards"]);
app.machines = [];

// enter in the filter
await start([["cards", cards], ["shop", shop]]);
side.filtering = true; side.filter.set_value("sho"); body = side.render(cx);
app.ran = [];
side.filter.fire("submit", cx);
eq("enter opens the first row that shows", app.ran, [["space.select", { id: "shop" }]]);
side.filtering = false;

const link = join(root, "link");
symlinkSync(shop, link);
await start([["shop", link], ["cards", cards]]);
eq("a repository reached through a link has its worktrees", drawn(body), ["shop", "  cards"]);

put([["cards", cards], ["notes", plain], ["shop", shop], ["auth", auth], ["tax", tax], ["shop two", join(shop, "src")]]);
body = await draw();
const menu = (id) => facts(id);
eq("the menu is told where a worktree is", [menu("cards").project, menu("shop").project, menu("notes").project], ["in", undefined, undefined]);
files.set("/app/dactyl/projects.json", JSON.stringify({ apart: { cards: true }, shut: {} }));
app.shared["dactyl.projects.rev"] += "y";
body = await draw(); body = await draw();
eq("and one taken out from the menu shows at the top level", [drawn(body)[0], menu("cards").project], ["cards", "out"]);
files.set("/app/dactyl/projects.json", null);
app.shared["dactyl.projects.rev"] += "y";
await draw();

const groups = (of) => { files.set("/app/dactyl/groups.json", JSON.stringify({ list: [{ id: "w", name: "Work" }], of })); app.shared["dactyl.groups.rev"] += JSON.stringify(of); };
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
