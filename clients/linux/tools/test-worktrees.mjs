// run: node clients/linux/tools/test-worktrees.mjs
// the worktree list driven by its keys: create, rename and delete in scratch repositories, and each refusal
import { chmodSync, readFileSync, writeFileSync, symlinkSync, mkdirSync, mkdtempSync, rmSync, existsSync, realpathSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { check, finish, fakeHost } from "./harness.mjs";

const out = realpathSync(mkdtempSync(join(tmpdir(), "worktrees-")));
process.on("exit", () => rmSync(out, { recursive: true, force: true }));
for (const k of Object.keys(process.env)) if (k.startsWith("GIT_")) delete process.env[k];
writeFileSync(join(out, "global"), '[user]\nname = a\nemail = a@example.com\n[init]\ndefaultBranch = main\n[protocol "file"]\nallow = always\n');
Object.assign(process.env, { HOME: out, GIT_CONFIG_GLOBAL: join(out, "global"), GIT_CONFIG_SYSTEM: "/dev/null", GIT_CEILING_DIRECTORIES: out });

const sh = (command, args, cwd) => spawnSync(command, args, { cwd, encoding: "utf8", timeout: 20000 });
const G = (cwd, ...args) => {
  const r = sh("git", args, cwd);
  if (r.status !== 0) throw new Error(`git ${args.join(" ")}: ${r.stderr}`);
  return r.stdout.trim();
};

// a person takes a while between two presses
const { now } = Date;
let ahead = 0;
Date.now = () => now() + ahead;
const wait = (ms) => { ahead += ms; };

let state;
const reset = () => { state = { shared: {}, spaces: [], panes: [], terminals: [], ran: [], told: [], focus: null }; };
const session = (id, name, folder, { cwd = folder, foreground = null, named = true } = {}) => {
  state.spaces.push({ id, name, named, folder, machine: null, tabs: [{ id: `${id}-tab` }] });
  state.panes.push({ pane: `${id}-pane`, tab: `${id}-tab`, terminal: `${id}-term`, cwd });
  state.terminals.push({ address: `${id}-term`, state: "live", program: { shell: true }, foreground });
};
let commands;
globalThis.H = {
  checking: () => false, layoutOptions: () => ({}), settings: () => ({}), window: () => ({}), props: () => ({ overlay: "o" }), theme: () => ({ foreground: "#ffffff" }), home: () => out, appHome: () => out, readTextFile: async (p) => (existsSync(p) ? readFileSync(p, "utf8") : null),
  spaces: () => state.spaces, panes: () => state.panes, terminals: () => state.terminals, focused: () => state.focus,
  shared: (k) => state.shared[k] ?? null, setShared: (k, v) => { state.shared[k] = v; },
  notify: (n) => state.told.push(n), closeOverlay: () => { state.closed = true; },
  exec: async (command, args, { cwd } = {}) => {
    const r = sh(command, args, cwd);
    if (r.error) throw r.error;
    const [from, to] = args.includes("move") && r.status === 0 ? args.slice(-2) : [];
    if (from) for (const p of state.panes) if (p.cwd === from) setTimeout(() => { p.cwd = to; }, 5);
    return { code: r.status, stdout: r.stdout, stderr: r.stderr };
  },
  run: (command, args) => {
    state.ran.push([command, args]);
    if (command.startsWith("dactyl-topbar.")) commands.run(command.slice(14), cx);
    if (command === "space.close") state.spaces = state.spaces.filter((s) => s.id !== args.id);
    if (command === "space.rename") state.spaces.find((s) => s.id === args.id).name = args.name;
  },
};
const load = fakeHost({ "main.js": "mods/dactyl-worktrees/main.js" });
const { InputState } = await load("gpui.js");
InputState.new = ({ value = "" } = {}) => {
  const on = {};
  return { on: (e, f) => { on[e] = f; }, value: () => value, focus() {}, set_selected_range() {}, type(v) { value = v; on.change(null, cx); }, enter() { on.submit(null, cx); } };
};
const List = (await load("main.js")).default;
const work = await load("dactyl-worktree-work.js");
commands = Object.create((await load("dactyl-extra.js")).ExtraCommands.prototype);

let jobs = [];
const cx = {
  notify() {}, bind_keys() {}, stop_propagation() {}, focus_handle: () => ({}), timer: { after() {}, every() {} },
  spawn: (f) => { jobs.push(f({ ...cx, sleep: () => new Promise((r) => setTimeout(r, 1)) })); },
};
const settle = async () => { while (jobs.length) { const now = jobs; jobs = []; await Promise.all(now); } };
const text = (el) => (typeof el === "string" ? el : (el?.kids ?? []).flat().map(text).filter(Boolean).join(" | "));
const find = (el, id) => (el?.calls?.some(([n, v]) => n === "id" && v === id) ? el : (el?.kids ?? []).flat().map((k) => find(k, id)).find(Boolean));

class Driver {
  // start: a palette command, or [verb, session] from that session's menu
  static async open(cwd, start) {
    state.focus = { cwd, space: null, pane: null };
    state.closed = false;
    if (Array.isArray(start)) { work.openWorktrees(...start); start = null; }
    if (start) commands.run(start, cx);
    const d = new Driver();
    d.view = new List();
    d.view.appear = {};
    d.view.init(null, cx);
    await settle();
    return d;
  }
  draw() { this.view.appear.on = (el) => el; return this.view.render(cx); }
  async key(name, more = {}) {
    wait(1000);
    await this.down(name, more);
    this.up(name);
  }
  up(name) { this.draw().calls.find(([n]) => n === "on_key_up")?.[1]({ key: name.replace("ctrl-", "") }, cx); }
  async click(id, count = 1) {
    const e = { click_count: count, modifiers: {} };
    find(this.draw(), id)?.calls.find(([n]) => n === "on_click")[1](e, cx);
    await settle();
  }
  async down(name, more = {}) {
    const [k, control] = name.startsWith("ctrl-") ? [name.slice(5), true] : [name, false];
    const root = this.draw();
    if (k === "enter") (this.view.act?.input ?? this.view.input).enter();
    else root.calls.find(([n]) => n === "on_key_down")[1]({ key: k, modifiers: { control }, ...more }, cx);
    await settle();
  }
  async type(v) { (this.view.act?.input ?? this.view.input).type(v); await settle(); }
  async pick(title) { this.view.sel = this.view.rows().findIndex((r) => r.title === title); }
  row() { return text(find(this.draw(), `dw-row-${this.view.sel - this.view.top}`)); }
}

let made = 0;
const repository = (...branches) => {
  reset();
  const at = join(out, `r${++made}`, "shop");
  mkdirSync(at, { recursive: true });
  G(at, "init", "-q");
  writeFileSync(join(at, "a.txt"), "hello\n");
  G(at, "add", ".");
  G(at, "commit", "-qm", "one");
  for (const b of branches) G(at, "worktree", "add", "-q", "-b", b, folder(at, b));
  session("home", "shop", at);
  return at;
};
const folder = (at, b) => `${at}.worktrees/${b.replace(/\//g, "-")}`;
const branches = (at) => G(at, "for-each-ref", "--format=%(refname:short)", "refs/heads").split("\n");
const publish = (at, branch) => {
  const bare = join(at, "../origin.git");
  G(at, "init", "-q", "--bare", bare);
  G(at, "remote", "add", "origin", bare);
  G(at, "push", "-q", "-u", "origin", branch);
};
let said = 0;
const commit = (at) => G(at, "commit", "-q", "--allow-empty", "-m", `more ${++said}`);

// create
{
  const at = repository("feat/cart");
  let d = await Driver.open(at);
  await d.type("fix totals");
  check("a new name says where the branch starts", d.row().includes("New branch from main"), d.row());
  await d.key("enter");
  check("enter makes the worktree and opens its session", existsSync(folder(at, "fix-totals")) && state.closed
    && JSON.stringify(state.ran.at(-1)) === JSON.stringify(["space.new", { name: "fix-totals", folder: folder(at, "fix-totals"), machine: "" }]), state.ran.at(-1));
  d = await Driver.open(at);
  await d.type("cart");
  check("a name inside another's finds that one first", d.view.rows()[0].title === "feat/cart" && d.view.rows()[1].branch.fresh);
  await d.key("ctrl-n");
  check("ctrl-n makes the typed one", existsSync(folder(at, "cart")) && branches(at).includes("cart"));
  d = await Driver.open(at);
  await d.key("ctrl-n");
  await d.type("cart");
  check("ctrl-n with nothing typed asks for a name and searches nothing", d.view.naming && d.view.rows().length === 1);
  await d.key("escape");
  check("escape goes back to the list", !d.view.naming && !state.closed && d.view.rows().length === 4);
  d = await Driver.open(at, "worktree_new");
  check("so does New worktree in the palette", d.view.naming);
  await d.key("escape");
  check("which escape closes", state.closed);
  d = await Driver.open(at);
  await d.type("feat");
  await d.key("ctrl-n");
  check("a name git cannot keep is refused", d.view.problem === "The branch feat/cart is in the way of that name" && !state.closed, d.view.problem);
  await d.type("a..b");
  await d.key("ctrl-n");
  check("so is one it does not take", d.view.problem === "Git does not take that as a branch name");
}

// rename
{
  const at = repository("feat/cart", "fix/totals");
  publish(at, "fix/totals");
  session("s1", "feat/cart", folder(at, "feat/cart"));
  session("s2", "my name", folder(at, "feat/cart"));
  writeFileSync(join(folder(at, "feat/cart"), "new.txt"), "");
  let d = await Driver.open(folder(at, "feat/cart"));
  check("the list opens on the worktree you are in", d.view.rows()[d.view.sel].title === "feat/cart");
  await d.key("ctrl-r");
  check("ctrl-r edits its name in the row, and says what follows", d.view.act.input.value() === "feat/cart" && d.row().includes("Its folder and session get the same name."), d.row());
  await d.key("escape");
  check("escape keeps the old name", !d.view.act && !state.closed && branches(at).includes("feat/cart"));
  await d.key("ctrl-r");
  for (const [name, said] of [["fix/totals", "There is already a branch called fix/totals"], ["main/x", "The branch main is in the way of that name"], ["a..b", "Git does not take that as a branch name"]]) {
    await d.type(name);
    await d.key("enter");
    check(`${name} is refused`, d.view.problem === said && existsSync(folder(at, "feat/cart")), d.view.problem);
  }
  mkdirSync(folder(at, "feat/taken"));
  await d.type("feat/taken");
  await d.key("enter");
  check("a folder in the way is refused, and nothing moved", d.view.problem === "There is already a folder called feat-taken" && branches(at).includes("feat/cart") && existsSync(folder(at, "feat/cart")), d.view.problem);
  await d.type("feat/basket");
  await d.key("enter");
  const to = folder(at, "feat/basket");
  check("enter renames the branch and the folder, with its changes", !d.view.problem && !existsSync(folder(at, "feat/cart")) && existsSync(join(to, "new.txt")) && G(to, "branch", "--show-current") === "feat/basket" && !branches(at).includes("feat/cart"), d.view.problem);
  check("and the session named after the branch, no other", state.spaces.map((s) => s.name).join() === "shop,feat/basket,my name");
  check("whose terminal is found there at once", d.view.sessions(to).length === 2);
  check("the list stays open on it", !state.closed && d.view.rows()[d.view.sel].title === "feat/basket" && d.view.rows()[d.view.sel].here);

  await d.pick("fix/totals");
  await d.key("ctrl-r");
  await d.type("fix/sums");
  await d.key("enter");
  check("a pushed branch asks first", d.view.problem === "origin keeps the name fix/totals. Press Enter again to rename." && branches(at).includes("fix/totals"), d.view.problem);
  await d.key("enter");
  check("its remote branch is not renamed, and it still follows that", G(at, "rev-parse", "--abbrev-ref", "fix/sums@{upstream}") === "origin/fix/totals" && G(at, "ls-remote", "--heads", "origin").endsWith("refs/heads/fix/totals"));

  G(at, "worktree", "add", "-q", "-b", "odd", join(at, "../mine"));
  session("s3", "odd", join(at, "../mine"), { foreground: { name: "vim", argv: ["vim", "a.txt"] } });
  d = await Driver.open(at);
  await d.pick("odd");
  await d.key("ctrl-r");
  check("a folder with its own name is not promised a new one", d.row().includes("Its session gets the same name."), d.row());
  await d.type("even");
  await d.key("enter");
  check("and stays where it is", !d.view.problem && existsSync(join(at, "../mine/a.txt")) && branches(at).includes("even"), d.view.problem);
}
{
  const at = repository("feat/cart", "held", "gone");
  session("s1", "feat/cart", folder(at, "feat/cart"), { foreground: { name: "vim", argv: ["vim", "a.txt"] } });
  G(at, "worktree", "lock", folder(at, "held"));
  rmSync(folder(at, "gone"), { recursive: true });
  G(at, "worktree", "add", "-q", "--detach", folder(at, "loose"));
  let d = await Driver.open(at);
  const loose = d.view.rows().find((r) => !r.w.branch).title;
  for (const [title, said] of [["main", "The main worktree keeps its name"], ["held", "This worktree is locked"], ["gone", "Its folder is gone"], [loose, "It has no branch to rename"]]) {
    await d.pick(title);
    await d.key("ctrl-r");
    check(`renaming ${title.split(" ")[0]} is refused`, d.view.problem === said && !d.view.act, d.view.problem);
  }
  await d.pick("feat/cart");
  await d.key("ctrl-r");
  await d.type("feat/basket");
  await d.key("enter");
  check("a running program is named first", d.view.problem === "vim a.txt may still look in the old folder. Press Enter again to rename.", d.view.problem);
  await d.type("feat/bag");
  check("another name takes the question back", !d.view.problem);
  await d.key("enter");
  await d.key("enter");
  check("the second enter renames", existsSync(folder(at, "feat/bag")) && state.spaces.some((s) => s.name === "feat/bag"));

  G(at, "worktree", "add", "-q", "-f", join(at, "../second"), "feat/bag");
  d = await Driver.open(at);
  await d.pick("feat/bag");
  await d.key("ctrl-r");
  check("a branch in two worktrees is refused", d.view.problem === "feat/bag is checked out in another worktree too", d.view.problem);
  d = await Driver.open(folder(at, "feat/bag"), "worktree_rename");
  check("Rename worktree in the palette refuses the same way", d.view.problem === "feat/bag is checked out in another worktree too", d.view.problem);
}
{
  const at = repository("feat/cart");
  const inner = join(at, "../inner");
  G(at, "clone", "-q", at, inner);
  G(folder(at, "feat/cart"), "submodule", "-q", "add", inner, "sub");
  G(folder(at, "feat/cart"), "commit", "-qm", "sub");
  let d = await Driver.open(folder(at, "feat/cart"), "worktree_rename");
  check("Rename worktree in the palette starts on the one you are in", d.view.act?.input.value() === "feat/cart");
  await d.type("feat/basket");
  await d.key("enter");
  check("submodules refuse a rename whole", d.view.problem === "It has submodules, and git cannot move or delete a worktree with those" && branches(at).includes("feat/cart") && existsSync(folder(at, "feat/cart")), d.view.problem);
  G(at, "worktree", "add", "-q", "-b", "plain", folder(at, "plain"));
  writeFileSync(join(at, ".git/hooks/reference-transaction"), "#!/bin/sh\nexit 1\n", { mode: 0o755 });
  d = await Driver.open(at);
  await d.pick("plain");
  await d.key("ctrl-r");
  await d.type("other");
  await d.key("enter");
  check("a repository's own hook is named first", d.view.problem === "Git runs this repository's reference-transaction. Press Enter again to rename.", d.view.problem);
  await d.key("enter");
  check("a branch git will not rename puts the folder back", d.view.problem && existsSync(folder(at, "plain")) && !existsSync(folder(at, "other")) && branches(at).includes("plain"), d.view.problem);
}

// delete
{
  const at = repository("feat/cart", "fix/totals", "solo", "held", "gone", "dirty", "docs");
  session("s1", "feat/cart", folder(at, "feat/cart"), { foreground: { name: "vim", argv: ["vim", "a.txt"] } });
  commit(folder(at, "solo"));
  commit(folder(at, "solo"));
  G(at, "worktree", "lock", folder(at, "held"));
  rmSync(folder(at, "gone"), { recursive: true });
  writeFileSync(join(folder(at, "dirty"), "new.txt"), "");
  G(at, "worktree", "add", "-q", "--detach", folder(at, "loose"));
  commit(folder(at, "loose"));
  let d = await Driver.open(folder(at, "docs"));
  const loose = d.view.rows().find((r) => !r.w.branch).title;
  for (const [title, said] of [["main", "The main worktree cannot be deleted"], ["docs", "This session is in that worktree. Switch to another one first."], ["held", "This worktree is locked"],
    ["dirty", "Commit or discard its change first"], [loose, "It has 1 commit on no branch. Make a branch there first."]]) {
    await d.pick(title);
    await d.key("ctrl-d");
    await d.key("ctrl-d");
    check(`deleting ${title.split(" ")[0]} is refused`, d.view.problem === said && !d.view.act, d.view.problem);
  }
  check("and all of them are there", ["docs", "held", "dirty", "loose"].every((b) => existsSync(folder(at, b))));

  await d.pick("feat/cart");
  await d.key("ctrl-d");
  check("the first press says what goes", existsSync(folder(at, "feat/cart")) && d.row().includes("Delete feat/cart?")
    && d.view.act.note === "Deletes its folder, with any files git ignores, and closes its session. vim a.txt is still running there. The branch stays unless you delete it too.", d.view.act?.note);
  await d.key("ctrl-d", { is_held: true });
  check("a held key is not a second press", existsSync(folder(at, "feat/cart")));
  await d.key("down");
  check("moving away takes it back", !d.view.act);
  await d.pick("feat/cart");
  await d.key("ctrl-d");
  await d.key("escape");
  check("so does escape", !d.view.act && !state.closed && existsSync(folder(at, "feat/cart")));
  await d.key("ctrl-b");
  check("ctrl-b alone does nothing", existsSync(folder(at, "feat/cart")) && !d.view.act);
  await d.key("ctrl-d");
  await d.key("ctrl-d");
  check("the second press deletes the folder, closes the session and keeps the branch", !existsSync(folder(at, "feat/cart")) && !state.spaces.some((s) => s.id === "s1") && branches(at).includes("feat/cart"), d.view.problem);
  check("the list stays open without it", !state.closed && !d.view.rows().some((r) => r.title === "feat/cart"));

  await d.pick("fix/totals");
  await d.key("ctrl-d");
  check("a branch with nothing of its own can go too", d.row().includes("Delete with branch"));
  await d.key("ctrl-b");
  check("ctrl-b deletes both", !existsSync(folder(at, "fix/totals")) && !branches(at).includes("fix/totals"), d.view.problem);

  await d.pick("solo");
  await d.key("ctrl-d");
  check("one with its own commits says so and is not offered", d.view.act.note.endsWith("The branch stays: it has 2 commits found nowhere else.") && !d.row().includes("Delete with branch"), d.view.act?.note);
  await d.key("ctrl-b");
  check("nor taken from the key", existsSync(folder(at, "solo")) && branches(at).includes("solo"));
  await d.key("enter");
  check("enter answers too, and the branch stays", !existsSync(folder(at, "solo")) && branches(at).includes("solo"));

  await d.pick("gone");
  await d.key("ctrl-d");
  await d.key("ctrl-d");
  check("one whose folder is gone leaves the list", !d.view.rows().some((r) => r.title === "gone"), d.view.problem);

  d = await Driver.open(at, "worktree_delete");
  check("Delete worktree in the palette picks one that can go, and deletes nothing", d.view.sel > 0 && !d.view.act);
}
{
  const at = repository("feat/cart");
  let d = await Driver.open(at);
  await d.pick("feat/cart");
  await d.key("ctrl-d");
  writeFileSync(join(folder(at, "feat/cart"), "late.txt"), "");
  await d.key("ctrl-d");
  check("a change made after the question stops it", d.view.problem === "It has changes that are not committed" && existsSync(folder(at, "feat/cart")), d.view.problem);
  rmSync(join(folder(at, "feat/cart"), "late.txt"));
  d = await Driver.open(at);
  await d.pick("feat/cart");
  await d.key("ctrl-d");
  commit(folder(at, "feat/cart"));
  await d.key("ctrl-b");
  check("a commit made after it keeps the branch", !existsSync(folder(at, "feat/cart")) && branches(at).includes("feat/cart") && d.view.problem.endsWith("it has commits that are nowhere else."), d.view.problem);

  G(at, "worktree", "add", "-q", "-b", "filtered", folder(at, "filtered"));
  G(at, "config", "filter.f.clean", "cat");
  d = await Driver.open(at);
  await d.pick("filtered");
  await d.key("ctrl-d");
  check("deleting names what git will run", d.view.act.note.endsWith("Git runs this repository's filter.f.clean."), d.view.act?.note);
  G(at, "config", "--unset", "filter.f.clean");
  G(at, "worktree", "add", "-q", folder(at, "feat/cart"), "feat/cart");
  writeFileSync(join(folder(at, "feat/cart"), "late.txt"), "");
  state.shared["dactyl.worktree.job"] = { verb: "delete", path: folder(at, "feat/cart"), main: at, machine: null, branch: "feat/cart", title: "feat/cart", at: Date.now() };
  await commands.worktreeGo(cx);
  check("a failure after the list is closed is a notice", state.told.at(-1)?.body === "It has changes that are not committed", state.told);
}
// from another session's menu
{
  const at = repository("feat/cart", "fix/totals", "dirty", "docs");
  for (const [id, b] of [["s1", "feat/cart"], ["s2", "fix/totals"], ["s3", "dirty"], ["s4", "docs"]]) session(id, b, folder(at, b));
  for (const s of state.spaces) s.tabs[0].active = true;
  writeFileSync(join(folder(at, "dirty"), "new.txt"), "");
  commit(folder(at, "feat/cart"));
  const elsewhere = join(out, "elsewhere");
  mkdirSync(elsewhere);
  let d = await Driver.open(elsewhere, ["", "s1"]);
  check("the list opens on the session's worktree, in its repository", d.view.rows()[d.view.sel]?.title === "feat/cart" && !d.view.rows().some((r) => r.here), d.view.state);
  check("and switches to no session", !state.ran.some(([c]) => c === "space.select"));
  d = await Driver.open(elsewhere, ["new", "s1"]);
  check("a new one starts where that session is", d.view.naming && d.view.fresh() === "New branch from feat/cart");
  await d.type("from-cart");
  await d.key("enter");
  check("with its commits", G(folder(at, "from-cart"), "rev-parse", "HEAD") === G(at, "rev-parse", "feat/cart"));
  d = await Driver.open(at, ["rename", "s2"]);
  check("rename edits that session's branch", d.view.act?.input.value() === "fix/totals");
  await d.type("fix/sums");
  await d.key("enter");
  check("and renames it", existsSync(folder(at, "fix/sums")) && state.spaces.find((s) => s.id === "s2").name === "fix/sums", d.view.problem);

  d = await Driver.open(at, ["delete", "s3"]);
  await d.key("ctrl-d");
  check("delete refuses uncommitted changes", d.view.problem === "Commit or discard its change first" && !d.view.act && existsSync(folder(at, "dirty")), d.view.problem);
  d = await Driver.open(folder(at, "docs"), ["delete", "s4"]);
  await d.key("ctrl-d");
  check("and the worktree of the shown session", d.view.problem.startsWith("This session is in that worktree.") && existsSync(folder(at, "docs")), d.view.problem);
  d = await Driver.open(at, ["delete", "s2"]);
  check("else it asks, and deletes nothing yet", d.row().includes("Delete fix/sums?") && existsSync(folder(at, "fix/sums")), d.view.problem);
  await d.key("ctrl-d");
  check("the first press of a key after a click in the menu is no answer", existsSync(folder(at, "fix/sums")) && Boolean(d.view.act));
  await d.key("ctrl-d");
  check("the key does it, closes that session, and the list goes on", !existsSync(folder(at, "fix/sums")) && !state.spaces.some((s) => s.id === "s2") && !d.view.problem && d.view.rows()[0].title === "main", d.view.problem);
  d = await Driver.open(at, ["rename", "closed"]);
  check("a session that is gone does not fall back to the shown one", d.view.state === "No folder is open" && !d.view.rows().length, d.view.state);
}
// answers that were not meant as one
const three = () => {
  const at = repository("cart", "docs", "totals");
  for (const b of ["cart", "docs", "totals"]) { session(b, b, folder(at, b)); state.spaces.at(-1).tabs[0].active = true; }
  return at;
};
const there = (at) => ["cart", "docs", "totals"].filter((b) => existsSync(folder(at, b))).join();
{
  const at = three();
  const pointer = { x: 300, y: 200 };
  globalThis.window = { mouse_position: () => ({ ...pointer }), viewport_size: () => ({ width: 1200, height: 700 }) };
  let d = await Driver.open(at, ["delete", "cart"]);
  await d.click("dw-both");
  wait(1000);
  await d.click("dw-both");
  check("a click where the menu was clicked deletes nothing", there(at) === "cart,docs,totals" && branches(at).includes("cart"));
  await d.click("dw-row-0");
  check("nor does it go to another session", !state.closed && Boolean(d.view.act));
  pointer.x += 50;
  await d.click("dw-both");
  check("once the pointer moved it answers", there(at) === "docs,totals" && !branches(at).includes("cart"), d.view.problem);
  wait(300);
  await d.click("dw-row-0");
  check("and one more click on that answer goes nowhere", !state.closed);
  d = await Driver.open(at);
  await d.pick("docs");
  wait(1000);
  await d.click("dw-remove");
  for (const count of [2, 3]) { wait(350); await d.click("dw-delete", count); }
  check("a triple click only asks, to the list's own question too", there(at) === "docs,totals" && Boolean(d.view.act));
  wait(350);
  await d.click("dw-delete", 4);
  check("who goes on clicking gets through", there(at) === "totals", d.view.problem);
  session("docs", "docs", at);
  G(at, "worktree", "add", "-q", folder(at, "docs"), "docs");
  d = await Driver.open(at);
  await d.pick("docs");
  wait(1000);
  await d.key("ctrl-d");
  wait(200);
  await d.down("ctrl-d");
  d.up("ctrl-d");
  check("a key so soon is no answer", there(at) === "docs,totals");
  wait(350);
  await d.down("ctrl-d");
  check("and does not put off the next one", there(at) === "totals", d.view.problem);
  d = await Driver.open(at, ["delete", "totals"]);
  wait(1600);
  await d.click("dw-delete");
  check("where the menu was clicked Delete works after a moment too", there(at) === "", d.view.problem);
  delete globalThis.window;
}
for (const [system, repeat] of [["x11", (d, k) => d.up(k)], ["wayland", () => {}]]) {
  const at = three();
  let d = await Driver.open(at);
  const hold = async (k, more) => { wait(660); for (let i = 0; i < 60; i++) { repeat(d, k); await d.down(k, more); wait(40); } };
  const held = system === "x11" ? {} : { is_held: true };
  await d.pick("cart");
  await d.down("ctrl-d");
  await hold("ctrl-d", held);
  check(`${system}: a held ctrl-d asks once and deletes nothing`, there(at) === "cart,docs,totals" && Boolean(d.view.act), there(at));
  d.up("ctrl-d");
  wait(200);
  await d.down("ctrl-d");
  await hold("ctrl-d", held);
  check(`${system}: pressed again and held it deletes that one, and asks about no other`, there(at) === "docs,totals" && !d.view.act, there(at));
  d.up("ctrl-d");
  wait(1000);

  d = await Driver.open(at, ["delete", "docs", "enter"]);
  await hold("enter");
  check(`${system}: an enter held from the menu answers nothing`, there(at) === "docs,totals" && Boolean(d.view.act));
  d = await Driver.open(at, ["rename", "docs", "enter"]);
  await hold("enter");
  check(`${system}: and ends no rename`, Boolean(d.view.act?.input) && !state.closed);
  d = await Driver.open(at, ["", "docs", "enter"]);
  await hold("enter");
  check(`${system}: and goes nowhere`, !state.closed);
  d = await Driver.open(at, ["delete", "docs", "enter"]);
  d.up("enter");
  await d.key("enter");
  check(`${system}: let go and pressed, it deletes`, there(at) === "totals", d.view.problem);
}
{
  const at = three();
  const d = await Driver.open(at, ["delete", "cart"]);
  wait(700);
  for (let i = 0; i < 60; i++) { wait(40); await d.down("ctrl-d"); }
  check("a ctrl-d that went down before the list had the keyboard deletes nothing", there(at) === "cart,docs,totals" && Boolean(d.view.act));
  d.up("ctrl-d");
  wait(200);
  await d.down("ctrl-d");
  check("let go and pressed it does", there(at) === "docs,totals", d.view.problem);
}
for (const stall of [1700, 2500, 60000]) {
  const at = three();
  const d = await Driver.open(at);
  await d.pick("cart");
  await d.down("ctrl-d");
  for (let i = 0; i < 10; i++) { wait(33); await d.down("ctrl-d"); }
  wait(stall);
  for (let i = 0; i < 20; i++) { await d.down("ctrl-d"); wait(33); }
  check(`a window that hears nothing for ${stall / 1000} s of a hold deletes nothing`, there(at) === "cart,docs,totals" && Boolean(d.view.act));
  // and when the release went to another view
  wait(5000);
  await d.down("ctrl-d");
  check("the press after a lost release is none", there(at) === "cart,docs,totals");
  d.up("ctrl-d");
  wait(200);
  await d.down("ctrl-d");
  check("the one after that is", there(at) === "docs,totals", d.view.problem);
}
// the menu's guard had the key going down, and the window stalled before the list heard any of it
for (const [system, marks] of [["x11", {}], ["wayland", { is_held: true }]]) {
  for (const key of ["ctrl-d", "ctrl-b", "enter"]) {
    const at = three();
    const d = await Driver.open(at, ["delete", "cart"]);
    wait(2000);
    await d.down(key, key === "enter" ? {} : marks);
    check(`${system}: the first repeat of ${key} heard after a stall deletes nothing`, there(at) === "cart,docs,totals" && Boolean(d.view.act), there(at));
  }
}
// what is typed right after a click in the menu is for the list, not for the guard
{
  const at = three();
  const { new: make } = InputState;
  let focused = 0;
  InputState.new = (options) => ({ ...make(options), focus() { focused++; } });
  const opened = async (verb, key) => {
    const later = [];
    work.openWorktrees(verb, "cart", key);
    const view = new List();
    view.appear = {};
    view.init(null, { ...cx, timer: { every() {}, after: (ms, f) => later.push([ms, f]) } });
    await settle();
    focused = 0;
    for (const [ms, f] of later) if (!ms) f(cx);
    return focused;
  };
  check("a list opened by a click takes the keyboard back at once", await opened("new", null) === 1);
  check("one opened by a key waits", await opened("new", "enter") === 0);
  InputState.new = make;
}
{
  const at = three();
  state.panes.find((p) => p.tab === "docs-tab").cwd = folder(at, "cart");
  let d = await Driver.open(at, ["delete", "cart"]);
  check("other sessions that close are named", d.view.act.note.includes("and closes the sessions cart and docs."), d.view.act?.note);
  state.shared["dactyl.worktrees.start"] = { verb: "delete", space: "cart", at: Date.now() - 5000 };
  state.focus = { cwd: at, space: "home", pane: null };
  const late = new Driver();
  late.view = new List();
  late.view.appear = {};
  late.view.init(null, cx);
  await settle();
  check("a late start still opens for its session, and asks nothing", late.view.cwd === folder(at, "cart") && !late.view.act);

  state.focus = { cwd: at };
  work.openWorktrees("delete", "totals");
  d = new Driver();
  d.view = new List();
  d.view.appear = {};
  d.view.init(null, cx);
  const { exec } = globalThis.H;
  globalThis.H.exec = (command, args, options) => { if (args.includes("rev-list")) d.view.input.type("docs"); return exec(command, args, options); };
  await settle();
  globalThis.H.exec = exec;
  check("typing while it looks takes the question back", !d.view.act && !d.view.busy);
  await d.key("enter");
  check("and enter goes to what was typed", state.closed);
}
{
  const at = three();
  const job = (b, more = {}) => work.removeWorktree({ path: folder(at, b), main: at, machine: null, branch: b, ...more }, cx).then(() => "", (e) => e.message);
  G(folder(at, "cart"), "switch", "-qc", "other");
  check("a worktree that changed its branch since is kept", await job("cart", { withBranch: true }) === "Another branch is checked out there now" && there(at) === "cart,docs,totals");
  G(at, "worktree", "add", "-q", "--detach", folder(at, "loose"));
  commit(folder(at, "loose"));
  check("so is one with new commits on no branch", (await job("loose", { branch: null })).startsWith("It has commits on no branch") && existsSync(folder(at, "loose")));

  G(at, "config", "branch.docs.description", "words");
  const { exec } = globalThis.H;
  globalThis.H.exec = async (command, args, options) => {
    const r = await exec(command, args, options);
    if (args.includes("rev-list")) G(at, "update-ref", "refs/heads/docs", G(at, "commit-tree", "-p", "main", "-m", "late", "main^{tree}"));
    return r;
  };
  const said = await job("docs", { withBranch: true });
  globalThis.H.exec = exec;
  check("a commit made in the last moment keeps its branch", said.startsWith("The worktree is deleted. Its branch docs stays:") && branches(at).includes("docs"), said);

  G(at, "config", "branch.totals.description", "words");
  check("a deleted branch leaves no settings or log", await job("totals", { withBranch: true }) === "" && !branches(at).includes("totals")
    && sh("git", ["config", "--get-regexp", "^branch\\.totals"], at).status === 1 && !existsSync(join(at, ".git/logs/refs/heads/totals")));
}
{
  const at = repository("cart", "base");
  commit(at);
  writeFileSync(join(folder(at, "base"), "a.txt"), "theirs\n");
  G(folder(at, "base"), "commit", "-qam", "theirs");
  writeFileSync(join(folder(at, "cart"), "a.txt"), "ours\n");
  G(folder(at, "cart"), "commit", "-qam", "ours");
  G(at, "tag", "kept", "cart");
  const second = folder(at, "second");
  G(at, "worktree", "add", "-q", "-f", second, "cart");
  sh("git", ["rebase", "base"], second);
  const said = await work.removeWorktree({ path: folder(at, "cart"), main: at, machine: null, branch: "cart", withBranch: true }, cx).catch((e) => e.message);
  const tried = await work.renameWorktree({ path: second, to: second, main: at, machine: null, branch: "cart", name: "new" }, cx).catch((e) => e.message);
  check("a worktree that changed its branch since is not renamed", tried === "Another branch is checked out there now" && branches(at).includes("cart") && !branches(at).includes("new"), tried);
  check("a branch being rebased elsewhere is kept", G(second, "branch", "--show-current") === "" && /in use in another worktree/.test(said) && branches(at).includes("cart"), said);
}
{
  const at = repository("cart");
  for (let i = 0; i < 4; i++) commit(folder(at, "cart"));
  G(at, "tag", "kept", "cart");
  const second = folder(at, "second");
  G(at, "worktree", "add", "-q", "-f", second, "cart");
  G(second, "bisect", "start", "cart", "main");
  const said = await work.removeWorktree({ path: folder(at, "cart"), main: at, machine: null, branch: "cart", withBranch: true }, cx).catch((e) => e.message);
  check("so is one being bisected", G(second, "branch", "--show-current") === "" && /in use in another worktree/.test(said) && branches(at).includes("cart"), said);
}
{
  const at = repository("cart", "docs", "totals", "usb");
  const job = (b) => work.removeWorktree({ path: folder(at, b), main: at, machine: null, branch: b, withBranch: true }, cx).then(() => "", (e) => e.message);
  const USED = /^Its branch \w+ is in use in another worktree$/;
  const gone = (b) => { G(at, "worktree", "lock", folder(at, b)); rmSync(folder(at, b), { recursive: true }); };
  for (let i = 0; i < 4; i++) commit(folder(at, "docs"));
  G(at, "tag", "kept", "docs");
  // a bisect keeps its branch also when another one is checked out meanwhile
  const second = folder(at, "second");
  G(at, "worktree", "add", "-q", "-f", second, "docs");
  G(second, "bisect", "start", "docs", "main");
  G(second, "switch", "-q", "--ignore-other-worktrees", "-c", "elsewhere");
  let said = await job("docs");
  check("a branch bisected where another one is checked out now is kept, with its worktree", USED.test(said) && existsSync(folder(at, "docs")) && branches(at).includes("docs"), said);
  const d = await Driver.open(at);
  await d.pick("docs");
  await d.key("ctrl-d");
  check("the question says so and does not offer the branch", d.view.act?.branch === false && d.view.act.note.includes("The branch stays: another worktree uses it."), d.view.act?.note ?? d.view.problem);
  gone("second");
  said = await job("docs");
  check("also when that one's folder is gone", USED.test(said) && existsSync(folder(at, "docs")), said);
  G(at, "worktree", "add", "-q", "-f", folder(at, "third"), "totals");
  rmSync(folder(at, "third"), { recursive: true });
  said = await job("totals");
  check("so is a branch checked out in a folder that is gone", USED.test(said) && existsSync(folder(at, "totals")), said);
  G(folder(at, "usb"), "switch", "-q", "--detach");
  gone("usb");
  said = await job("cart");
  check("a locked worktree that is gone stops no other branch", said === "" && !branches(at).includes("cart") && !existsSync(folder(at, "cart")), said);
}
{
  const at = repository("cart");
  const bare = join(at, "../bare.git");
  G(at, "clone", "-q", "--bare", at, bare);
  G(bare, "worktree", "add", "-q", join(at, "../linked"), "cart");
  session("bare", "bare", bare);
  for (const verb of ["rename", "delete"]) {
    const d = await Driver.open(at, [verb, "bare"]);
    check(`${verb} for a session in no worktree says so`, d.view.problem === "This session is in none of these worktrees" && !d.view.act, d.view.problem);
  }
}
{
  const at = repository("outer");
  writeFileSync(join(at, ".git/info/exclude"), ".trees\n");
  const inner = join(folder(at, "outer"), ".trees/inner");
  G(at, "worktree", "add", "-q", "-b", "inner", inner);
  writeFileSync(join(inner, "new.txt"), "");
  const d = await Driver.open(at);
  await d.pick("outer");
  await d.key("ctrl-d");
  check("a worktree with another inside is refused", d.view.problem === "Another worktree is inside its folder" && !d.view.act, d.view.problem);
  const said = await work.removeWorktree({ path: folder(at, "outer"), main: at, machine: null, branch: "outer" }, cx).catch((e) => e.message);
  await d.key("ctrl-r");
  check("nor is it renamed, as that moves the other", d.view.problem === "Another worktree is inside its folder" && !d.view.act, d.view.problem);
  const job = { path: folder(at, "outer"), main: at, machine: null, branch: "outer", name: "new" };
  const moved = await work.renameWorktree({ ...job, to: folder(at, "new") }, cx).catch((e) => e.message);
  check("also when it came after the name was asked", moved === "Another worktree is inside its folder" && existsSync(inner) && branches(at).includes("outer"), moved);
  const own = join(at, "../own");
  G(at, "worktree", "add", "-q", "-b", "stays", own);
  G(at, "worktree", "add", "-q", "-b", "deep", join(own, ".trees/deep"));
  const kept = await work.renameWorktree({ ...job, path: own, to: own, branch: "stays", name: "stayed" }, cx).catch((e) => e.message);
  check("one whose folder stays can be", kept === undefined && branches(at).includes("stayed"), kept);
  check("a delete refuses too when it came after the question", said === "Another worktree is inside its folder" && existsSync(join(inner, "new.txt")), said);
  G(at, "worktree", "lock", inner);
  rmSync(inner, { recursive: true });
  const away = await Driver.open(at);
  await away.pick("outer");
  await away.key("ctrl-d");
  check("one inside that is locked and gone is called that", away.view.problem === "A worktree inside its folder is locked, and that one's folder is not there" && !away.view.act, away.view.problem);
}
{
  const at = three();
  const link = join(at, "../link");
  symlinkSync(folder(at, "cart"), link);
  session("linked", "linked", link);
  let d = await Driver.open(link, "worktree_delete");
  check("a folder reached through a link is the worktree you are in", d.view.rows().find((r) => r.here)?.title === "cart");
  state.panes.push({ pane: "block", tab: "docs-tab", terminal: null, cwd: null });
  const docs = { ...state.spaces.find((s) => s.id === "docs"), folder: at };
  check("with a block focused the session is where its terminal is", work.placeOf(docs, { space: "docs", tab: "docs-tab", pane: "block", cwd: null }).cwd === folder(at, "docs"));
  d = await Driver.open(at);
  await d.pick("docs");
  await d.key("ctrl-d");
  const { load } = d.view;
  let drawn;
  d.view.load = async function (cx) { const done = load.call(this, cx); await done; drawn = text(d.draw()); };
  await d.key("ctrl-d");
  check("a deleted row's words do not move to the next", there(at) === "cart,totals" && !drawn.includes("Deleting"), drawn);
}
// a repository with very many worktrees
{
  const at = repository("cart");
  const d = await Driver.open(at);
  const name = (i) => `wt${String(i).padStart(3, "0")}`;
  const folders = Array.from({ length: 199 }, (_x, i) => `${at}.worktrees/${name(i)}`);
  d.view.worktrees = [d.view.worktrees[0], ...folders.map((path, i) => ({ path, branch: name(i), head: "", commit: "", bare: false, locked: false, missing: false, main: false }))];
  for (let i = 0; i < 100; i++) session(`many${i}`, name(i), at, { cwd: `${folders[i]}/src` });
  const asked = { spaces: 0, panes: 0 };
  const { spaces, panes } = H;
  H.spaces = () => { asked.spaces++; return spaces(); };
  H.panes = () => { asked.panes++; return panes(); };
  const inView = () => { const drawn = d.draw(); return [...Array(200).keys()].map((k) => find(drawn, `dw-row-${k}`)).filter(Boolean).map(text); };
  asked.spaces = asked.panes = 0;
  const first = d.draw();
  check("200 worktrees are drawn with one look at the sessions", asked.spaces === 1 && asked.panes === 1, asked);
  check("and only the rows in view", inView().length === 10, inView().length);
  check("a row with a session in a folder inside it says Open", text(find(first, "dw-row-1")) === "wt000 | Open", text(find(first, "dw-row-1")));
  for (let i = 0; i < 15; i++) d.draw().calls.find(([n]) => n === "on_key_down")[1]({ key: "pagedown", modifiers: {} }, cx), d.draw();
  check("moving to the 151st brings it into view", d.view.sel === 150 && d.row().startsWith("wt149") && inView().length === 10, d.row());
  const wheel = (dy) => find(d.draw(), "dw-rows").calls.find(([n]) => n === "on_scroll_wheel")?.[1]({ delta: { x: 0, y: dy } }, cx);
  const top = d.view.top;
  wheel(-96);
  d.draw();
  check("the wheel moves the list, and the selection stays in view", d.view.top === top + 3 && d.view.sel === 150 && d.view.sel >= d.view.top && inView().length === 10, [top, d.view.top, d.view.sel]);
  wheel(-20);
  d.draw();
  wheel(-20);
  d.draw();
  check("small turns of it add up", d.view.top === top + 4, d.view.top);
  const { settings } = H;
  H.settings = () => ({ zoom: 2 });
  wheel(-64);
  d.draw();
  check("and go as far on screen at any zoom", d.view.top === top + 5, d.view.top);
  H.settings = settings;
  wheel(1e6);
  d.draw();
  check("and it stops at the first row", d.view.top === 0 && d.view.sel === 9, [d.view.top, d.view.sel]);
  check("the list has a scrollbar", Boolean(find(d.draw(), "dw-bar")));
  d.view.sel = 5;
  await d.key("ctrl-d");
  wheel(-32);
  d.draw();
  check("a question stays while its row is in view", d.view.sel === 5 && Boolean(d.view.act), d.view.problem);
  wheel(-960);
  d.draw();
  check("and goes when the wheel takes the row out", !d.view.act && d.view.sel === d.view.top, [d.view.sel, d.view.top]);
  await d.type("wt19");
  check("filtering starts at the top of what it finds", d.view.top === 0 && inView()[0].startsWith("wt19"), inView()[0]);
  Object.assign(H, { spaces, panes });
}
{
  const { sessionsByWorktree } = await load("dactyl-worktrees.js");
  const on = (path) => ({ path, bare: false });
  const at = (worktrees, ...folders) => [...sessionsByWorktree(worktrees, folders.map((folder, i) => ({ id: i, folder, machine: null, tabs: [] })), null)]
    .map(([path, all]) => `${path} ${all.map((s) => s.id).join()}`).join(", ");
  check("a folder is the deepest worktree around it", at([on("/r"), on("/r/in/w")], "/r/in/w/src/", "/r/in/wider", "/other", "") === "/r/in/w 0, /r 1",
    at([on("/r"), on("/r/in/w")], "/r/in/w/src/", "/r/in/wider", "/other", ""));
  check("windows folders match in either case and with either slash", at([on("C:\\r\\Shop")], "c:/r/shop/src", "C:\\R\\SHOP", "C:\\r\\shopping") === "C:\\r\\Shop 0,1",
    at([on("C:\\r\\Shop")], "c:/r/shop/src", "C:\\R\\SHOP", "C:\\r\\shopping"));
}
// new worktrees where worktrunk puts them, asked of a stand-in for `wt step eval`
{
  const bin = join(out, "bin");
  mkdirSync(bin, { recursive: true });
  writeFileSync(join(bin, "wt"), `#!/bin/sh
[ "$1 $2 $3 $4" = "step eval --format json" ] || exit 2
printf '%s\\n' "$5" >>"$HOME/asked"
name=\${5#*"('"}; name=$(printf %s "\${name%"')"*}" | tr / -)
git config --local --get worktrunk.default-branch >/dev/null || git config --local worktrunk.default-branch guessed
case $(cat "$HOME/mode" 2>/dev/null) in
  fail) printf '\\342\\226\\262 User config failed to parse, skipping\\n\\033[31m\\342\\234\\227\\033[0m Failed to read the config\\nhint: fix it\\n' >&2; exit 1 ;;
  relative) result=trees/$name ;;
  *) result=$HOME/central/shop/$name ;;
esac
printf '{"name":"eval","template":"t","result":"%s"}\\n' "$result"
`);
  chmodSync(join(bin, "wt"), 0o755);
  const { PATH, SHELL } = process.env;
  Object.assign(process.env, { PATH: `${bin}:${PATH}`, SHELL: "/bin/sh" });
  const central = (name) => join(out, "central/shop", name);
  const asked = () => (existsSync(join(out, "asked")) ? readFileSync(join(out, "asked"), "utf8").split("\n").filter(Boolean) : []);
  const mode = (value) => writeFileSync(join(out, "mode"), value);
  const settings = (directory) => writeFileSync(join(out, "settings.json"), JSON.stringify({ worktrees: { directory } }));
  const under = (d) => text(find(d.draw(), "dw-under"));
  const shown = async (d) => { d.draw(); await settle(); return under(d); };
  settings("worktrunk");

  const at = repository();
  let d = await Driver.open(at);
  await d.type("feat/cart");
  check("while worktrunk is asked the line says so", under(d) === "Asking Worktrunk", under(d));
  await settle();
  check("the folder it names is shown before anything is made", under(d) === "~/central/shop/feat-cart" && !existsSync(central("feat-cart")), under(d));
  await d.key("enter");
  check("and that is where the worktree goes", existsSync(central("feat-cart")) && branches(at).includes("feat/cart") && state.ran.at(-1)[1].folder === central("feat-cart"), state.ran.at(-1));
  const cached = () => sh("git", ["config", "--local", "--get", "worktrunk.default-branch"], at).stdout.trim();
  check("asking leaves no default branch behind in the repository's config", cached() === "", cached());
  check("asked once, with the name in the template's quotes", JSON.stringify(asked()) === JSON.stringify(["{{ expected_worktree_path_of_branch('feat/cart') }}"]), asked());

  session("s1", "feat/cart", central("feat-cart"));
  const { sessionsByWorktree, parseWorktrees } = await load("dactyl-worktrees.js");
  const { repositoryOf } = await load("dactyl-projects.js");
  const trees = parseWorktrees(G(at, "worktree", "list", "--porcelain"));
  check("a session there is that worktree's", sessionsByWorktree(trees, state.spaces, null, state.panes).get(central("feat-cart"))?.[0].id === "s1");
  const [mine, theirs] = await Promise.all([repositoryOf(at), repositoryOf(central("feat-cart"))]);
  check("and it is grouped under its project", theirs?.linked && theirs.key === mine.key, [mine, theirs]);
  d = await Driver.open(at);
  check("it is listed", d.view.rows().some((r) => r.w?.path === central("feat-cart")));
  await d.pick("feat/cart");
  await d.key("ctrl-d");
  await d.key("ctrl-d");
  check("and removed", !existsSync(central("feat-cart")), d.view.problem);

  const nothing = async (name, what, says) => {
    d = await Driver.open(at);
    await d.type(name);
    const line = await shown(d);
    check(`${what}: said before enter`, line.includes(says), line);
    await d.key("enter");
    check(`${what}: and nothing is made`, d.view.problem.includes(says) && !state.closed && !branches(at).includes(name) && trees.length === 2 && G(at, "worktree", "list").split("\n").length === 1, d.view.problem);
  };
  const before = asked().length;
  await nothing("it's", "a quote in a name", "cannot be asked about a name with quotes, braces or backslashes");
  await nothing("a{{b}}", "braces", "cannot be asked about a name with quotes, braces or backslashes");
  await nothing('say"hi', "a double quote", "cannot be asked about a name with quotes, braces or backslashes");
  check("worktrunk never saw those", asked().length === before, asked().slice(before));
  mode("fail");
  await nothing("sage", "worktrunk fails", "Worktrunk: Failed to read the config");
  check("and a failed asking leaves none either", cached() === "", cached());
  G(at, "config", "worktrunk.default-branch", "theirs");
  await nothing("basil", "their own cached default branch", "Worktrunk: Failed to read the config");
  check("one that was there stays", cached() === "theirs", cached());
  mode("relative");
  await nothing("sage", "a relative path", "did not give a full path: trees/sage");
  mode("");
  process.env.PATH = PATH;
  await nothing("sage", "no worktrunk", "Worktrunk (wt) was not found");
  process.env.PATH = `${bin}:${PATH}`;
  const exec = H.exec;
  H.exec = async (command, args, options) => { if (args.join(" ").includes("step eval")) throw new Error("`herdr.exec`: sh took longer than 8 s and was stopped"); return exec(command, args, options); };
  await nothing("sage", "a slow one", "did not answer within 8 seconds");
  H.exec = exec;

  d = await Driver.open(at);
  await d.type("main-too");
  writeFileSync(join(bin, "wt"), `#!/bin/sh\nprintf '{"result":"%s"}\\n' "${at}"\n`);
  await d.key("enter");
  check("the default branch's answer, the repository itself, is refused", d.view.problem === "Worktrunk keeps main-too in the repository's own folder", d.view.problem);

  G(at, "config", "dactyl.worktrees", join(out, "gits"));
  d = await Driver.open(at);
  await d.type("tea");
  await d.key("enter");
  check("git's dactyl.worktrees still comes first", existsSync(join(out, "gits/shop/tea")), d.view.problem);
  rmSync(join(out, "settings.json"));
  Object.assign(process.env, { PATH, SHELL });
}
// the settings row offers it where wt is found, and keeps showing it once chosen
{
  const more = fakeHost({ "rows.js": "mods/dactyl-settings/rows-system.js", "system.js": "mods/dactyl-settings/system.js" });
  const { systemRows } = await more("rows.js");
  Object.assign(H, { machines: () => [], updates: () => null, agents: () => [] });
  const row = (folder, worktrunk) => {
    const rows = [];
    const view = { read: () => folder, system: { server: null, hooks: null, installed: [], worktrunk }, save() {} };
    systemRows(view, rows, (section, id, title, control) => rows.push({ id, title, ...control }));
    return rows.find((r) => r.id === "worktrees");
  };
  const choices = (r) => r.typed("").map((c) => c.value);
  check("offered where wt is found", JSON.stringify(choices(row("", true))) === JSON.stringify([undefined, "worktrunk", "choose"]), choices(row("", true)));
  check("and nowhere else", JSON.stringify(choices(row("", false))) === JSON.stringify([undefined, "choose"]), choices(row("", false)));
  check("off until chosen", row("", true).shown === "Beside the repository" && row("", true).value === undefined);
  check("a choice stays shown when wt is gone", row("worktrunk", false).shown === "Where Worktrunk puts them" && choices(row("worktrunk", false)).includes("worktrunk"));
}
finish();
