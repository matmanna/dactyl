// run: node clients/linux/tools/test-tabnames.mjs
// tabs named after their worktree's folder or git branch: what git is asked, what each list reads, and what falls back
import { check, eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost();
const world = { shared: {}, asked: [], watches: new Map(), away: false };
const repos = {
  "/h/shop": { top: "/h/shop", dir: "/h/shop/.git", head: "main" },
  "/h/shop-checkout/src": { top: "/h/shop-checkout", dir: "/h/shop/.git/worktrees/shop-checkout", head: "fix-checkout" },
  "/h/shop-detached": { top: "/h/shop-detached", dir: "/h/shop/.git/worktrees/shop-detached", head: null },
};
globalThis.H = {
  exec: async (_env, args, { cwd, on }) => {
    world.asked.push([cwd, on ?? null, args.includes("symbolic-ref") ? "head" : "top"]);
    const repo = repos[cwd];
    if (!repo) return { code: 128, stdout: "", stderr: "fatal: not a git repository" };
    if (args.includes("symbolic-ref")) return { code: repo.head ? 0 : 1, stdout: repo.head ? `${repo.head}\n` : "", stderr: "" };
    return { code: 0, stdout: `${repo.top}\n${repo.dir}\n`, stderr: "" };
  },
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; }, home: () => "/h", terminals: () => [],
  watchFolder: (dir) => {
    let end;
    const watch = new Promise((r) => { end = r; });
    watch.cancel = () => { world.watches.delete(dir); end([]); };
    world.watches.set(dir, (paths) => { world.watches.delete(dir); end(paths); });
    return watch;
  },
};
const { tabLabel, tabTip } = await load("dactyl-icons.js");
const { TabPlaces } = await load("dactyl-tabwatch.js");

const cx = { spawn: (fn) => { fn(cx); }, notify: () => {} };
const settle = () => new Promise((r) => setTimeout(r, 10));
const shell = { key: "shell", name: "zsh" }, claude = { key: "claude", name: "Claude Code", agent: true };
const pane = (tab, cwd, more) => ({ pane: `p-${tab}`, terminal: `t-${tab}`, tab, cwd, branch: null, title: "", program: shell, ...more });
const spaces = [{ id: "s", tabs: ["a", "b", "c", "d"].map((id) => ({ id })) }, { id: "rx0123abcd-1", tabs: [{ id: "far" }] }, { id: "m", machine: "box", tabs: [{ id: "e" }] }];
let panes = [
  pane("a", "/h/shop-checkout/src", { program: claude, title: "Retry the payment" }),
  pane("a", "/h/shop", { pane: "p2", focused: true }),
  pane("b", "/tmp"), pane("c", "/h/shop-detached"), pane("d", null), pane("far", "/h/shop"), pane("e", "/h/shop"),
];
const places = new TabPlaces();
const draw = async () => { places.follow(spaces, panes, cx); await settle(); places.follow(spaces, panes, cx); };
const names = () => ["a", "b", "c", "d", "far", "e"].map((id) => tabLabel({ id }, panes.find((p) => p.tab === id)));

await draw();
eq("off, nothing is asked", world.asked.length, 0);
eq("and names are as before", names(), ["Retry the payment", "zsh", "zsh", "zsh", "zsh", "zsh"]);

world.shared["dactyl.tabs.name"] = "folder";
await draw();
eq("the worktree's folder, from its first pane; elsewhere as before", names(), ["shop-checkout", "zsh", "shop-detached", "zsh", "zsh", "shop"]);
check("a machine's folder is asked about on that machine", world.asked.some(([cwd, on]) => cwd === "/h/shop" && on === "box"));
check("a rex server's is not asked about", !world.asked.some(([cwd, on]) => cwd === "/h/shop" && on === null));
const count = world.asked.length;
await draw();
eq("another draw asks nothing", world.asked.length, count);

world.shared["dactyl.tabs.name"] = "branch";
eq("the branch; a detached head falls back", names(), ["fix-checkout", "zsh", "zsh", "zsh", "zsh", "main"]);
eq("the agent's title stays in the tooltip", tabTip({ id: "a" }, panes[0]), "Retry the payment");
eq("a shell needs none", tabTip({ id: "e" }, panes.at(-1)), null);
eq("a name given by hand wins", tabLabel({ id: "a", named: true, name: "mine" }, panes[0]), "mine");
eq("and has no tooltip", tabTip({ id: "a", named: true, name: "mine" }, panes[0]), null);

check("this computer's git folders are watched", world.watches.has("/h/shop/.git/worktrees/shop-checkout"));
check("not a machine's", !world.watches.has("/h/shop/.git"));
repos["/h/shop-checkout/src"].head = "retry";
world.watches.get("/h/shop/.git/worktrees/shop-checkout")(["/h/shop/.git/worktrees/shop-checkout/index"]);
await settle();
const before = world.asked.length;
world.watches.get("/h/shop/.git/worktrees/shop-checkout")(["/h/shop/.git/worktrees/shop-checkout/HEAD"]);
await settle();
await draw();
eq("a git switch shows, and only a change of HEAD asks", [names()[0], world.asked.length - before], ["retry", 2]);

panes = [pane("a", "/h/shop"), ...panes.slice(1)];
places.follow(spaces, panes, cx);
eq("after a cd the old name stays until git answers", names()[0], "retry");
await settle();
places.follow(spaces, panes, cx);
eq("then the new one shows", names()[0], "main");
check("the folder left behind is not watched", !world.watches.has("/h/shop/.git/worktrees/shop-checkout"));
panes = [pane("a", "/tmp"), ...panes.slice(1)];
await draw();
eq("outside a repository the program's name is back", names()[0], "zsh");

delete world.shared["dactyl.tabs.name"];
await draw();
eq("turned off, names and watches are gone", [names()[0], world.watches.size, Object.keys(world.shared["dactyl.tabs.places"]).length], ["zsh", 0, 0]);
finish();
