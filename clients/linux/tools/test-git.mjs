// run: node clients/linux/tools/test-git.mjs [windows]
// with windows the window asks git as it does there, in the same repositories
// the window's git calls in scratch repositories whose own config names programs that leave a mark
import { readFileSync, writeFileSync, appendFileSync, readdirSync, mkdirSync, mkdtempSync, rmSync, existsSync, utimesSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { check, finish } from "./harness.mjs";

const windows = process.argv[2] === "windows";
const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "git-"));
const mod = join(out, "mod");
mkdirSync(mod);
const globalConfig = join(out, "global");
const USER = '[user]\nname = a\nemail = a@example.com\n[init]\ndefaultBranch = main\n[protocol "file"]\nallow = always\n';
writeFileSync(join(out, "system"), "");
for (const k of Object.keys(process.env)) if (k.startsWith("GIT_")) delete process.env[k];
Object.assign(process.env, { HOME: out, GIT_CONFIG_GLOBAL: globalConfig, GIT_CONFIG_SYSTEM: join(out, "system"), GIT_CEILING_DIRECTORIES: out });

const host = ["herdr", "gpui-kit", "gpui-base"];
const copy = (from, to) => writeFileSync(join(mod, to), readFileSync(from, "utf8").replace(new RegExp(`from "(${host.join("|")})"`, "g"), 'from "./host.js"'));
writeFileSync(join(mod, "package.json"), '{"type":"module"}');
for (const f of readdirSync(`${here}shared`)) copy(`${here}shared/${f}`, f);
copy(`${here}mods/dactyl-worktrees/main.js`, "main.js");
const names = new Set();
for (const f of readdirSync(mod)) {
  for (const m of readFileSync(join(mod, f), "utf8").matchAll(/import \{([^}]*)\} from "\.\/host\.js"/g)) for (const n of m[1].split(",")) if (n.trim()) names.add(n.trim().split(" ")[0]);
}
const real = ["exec", "shared", "setShared", "View", "spaces", "home", "readTextFile"];
writeFileSync(join(mod, "host.js"), `
import { spawnSync } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
export const state = { shared: {} };
export const exec = async (command, args, { cwd } = {}) => {
  const r = spawnSync(command, args, { cwd, encoding: "utf8", timeout: 20000 });
  if (r.error) throw r.error;
  return { code: r.status, stdout: r.stdout, stderr: r.stderr };
};
export const shared = (k) => state.shared[k] ?? null, setShared = (k, v) => { state.shared[k] = v; };
export class View {}
export const spaces = () => [], home = () => ${JSON.stringify(windows ? "C:\\Users\\u" : "/h")};
export const readTextFile = async (path) => {
  try {
    if (!statSync(path).isFile()) throw new Error("Not a regular file");
    return readFileSync(path, "utf8");
  } catch (e) {
    if (e.code === "ENOENT") return null;
    throw e;
  }
};
${[...names].filter((n) => !real.includes(n)).map((n) => `export const ${n} = () => null;`).join("\n")}
`);
const { git, STATUS, ownPrograms, readPrograms, checkoutPrograms } = await import(join(mod, "dactyl-git.js"));
const { state } = await import(join(mod, "host.js"));
const Popup = (await import(join(mod, "main.js"))).default;

const ran = join(out, "ran");
const program = join(out, "program.sh");
writeFileSync(program, `#!/bin/sh\necho >>"${ran}"\ncat 2>/dev/null\n`, { mode: 0o755 });
// stands in for a connection, so it answers nothing and ends
const dial = join(out, "dial.sh");
writeFileSync(dial, `#!/bin/sh\necho >>"${ran}"\nexit 1\n`, { mode: 0o755 });
const run = (cwd, ...args) => {
  const r = spawnSync("git", args, { cwd, encoding: "utf8", timeout: 20000 });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")}: ${r.stderr}`);
  return r.stdout.trim();
};
let made = 0;
const repository = (config = []) => {
  writeFileSync(globalConfig, USER);
  const at = join(out, `r${++made}`);
  mkdirSync(at);
  run(at, "init", "-q");
  writeFileSync(join(at, ".gitattributes"), "*.txt filter=f diff=f\n");
  writeFileSync(join(at, "a.txt"), "hello\n");
  run(at, "add", ".");
  run(at, "commit", "-qm", "one");
  run(at, "branch", "other");
  for (const [k, v = program] of config) run(at, "config", k, v);
  return at;
};
const marks = async (cwd, call) => {
  rmSync(ran, { force: true });
  if (existsSync(join(cwd, "a.txt"))) utimesSync(join(cwd, "a.txt"), new Date(), new Date(Date.now() - 1000 * (60 + Math.floor(Math.random() * 1e6))));
  const r = await call();
  return [existsSync(ran), r];
};
const plain = (cwd, ...args) => marks(cwd, () => spawnSync("git", args, { cwd, encoding: "utf8", timeout: 20000 }));
const LIST = ["worktree", "list", "--porcelain"];
const REFS = ["for-each-ref", "--sort=-committerdate", "--format=%(refname)", "refs/heads", "refs/remotes"];
const FILES = ["ls-files", "--cached", "--others", "--exclude-standard"];
const BASE = ["config", "--type=path", "--get", "dactyl.worktrees"];
const ASKS = [["config", "--list", "--show-scope", "--includes", "-z"], ["rev-parse", "--git-path", "hooks"], ["rev-parse", "--git-common-dir"]];
const quiet = async (cwd, calls) => {
  for (const args of [...calls, ...ASKS]) if ((await marks(cwd, () => git(args, { cwd })))[0]) return false;
  return true;
};
const popup = (cwd) => Object.assign(new Popup(), { cwd, machine: null, home: "/h", worktrees: [], branches: [], remotes: [], dirty: new Map(), unread: new Set(), sel: 0, top: 0, input: { value: () => "" }, close() { this.closed = true; }, show() {} });
const cx = { notify() {} };

for (const key of ["core.fsmonitor", "core.pager", "pager.status", "core.sshCommand", "core.gitProxy", "core.askPass", "credential.helper", "diff.external", "diff.f.textconv", "diff.f.command", "core.alternateRefsCommand", "gpg.program", "gc.recentObjectsHook", "alias.status"]) {
  const at = repository([[key]]);
  check(`${key} is not run by a read`, await quiet(at, [LIST, REFS, FILES, BASE, STATUS]) && (await readPrograms({ cwd: at })).length === 0);
}

for (const key of ["filter.f.clean", "filter.f.process"]) {
  const at = repository([[key]]);
  check(`plain git status runs ${key}`, (await plain(at, "status", "--porcelain"))[0]);
  check("the other reads do not", await quiet(at, [LIST, REFS, FILES, BASE]));
  const view = popup(at);
  const [seen] = await marks(at, () => view.load(cx));
  check("nor does the popup, which says so", !seen && view.worktrees.length === 1 && view.detail({ kind: "open", w: view.worktrees[0] }) === "Changes not read");
}

{
  const at = repository();
  writeFileSync(join(at, "new.txt"), "");
  appendFileSync(globalConfig, `[filter "f"]\nclean = ${program}\nsmudge = ${program}\n`);
  let view = popup(at);
  let [seen] = await marks(at, () => view.load(cx));
  check("a filter in the user's own config still runs", seen && view.dirty.get(at) === 1 && (await checkoutPrograms({ cwd: at })).length === 0);
  run(at, "config", "filter.f.clean", program);
  check("so does the same one set again in the repository", (await readPrograms({ cwd: at })).length === 0);
  run(at, "config", "filter.f.clean", `${program} other`);
  check("a different one does not", (await readPrograms({ cwd: at })).join() === "filter.f.clean");
}

{
  const at = repository([["include.path", "more"], ["extensions.worktreeConfig", "true"]]);
  run(at, "config", "-f", ".git/more", "filter.f.clean", program);
  run(at, "config", "--worktree", "filter.f.process", program);
  check("included and per-worktree config is read", (await readPrograms({ cwd: at })).sort().join() === "filter.f.clean,filter.f.process");
  const later = repository([["includeIf.onbranch:other.path", "more"]]);
  check("an include with a condition counts", (await checkoutPrograms({ cwd: later })).join() === "includeif.onbranch:other.path");
}

{
  const inner = repository();
  const at = repository();
  run(at, "submodule", "-q", "add", inner, "sub");
  run(at, "commit", "-qm", "sub");
  run(join(at, "sub"), "config", "filter.f.clean", program);
  const old = () => utimesSync(join(at, "sub/a.txt"), new Date(), new Date(Date.now() - 1e9 * Math.random()));
  old();
  check("plain git status runs a submodule's filter", (await plain(at, "status", "--porcelain"))[0]);
  old();
  check("the window's does not", await quiet(at, [STATUS]));
  run(join(at, "sub"), "commit", "-q", "--allow-empty", "-m", "two");
  check("a submodule's new commit still counts", (await git(STATUS, { cwd: at })).stdout === " M sub\n");
}

for (const [name, config] of [
  ["remote.origin.uploadpack", [["remote.origin.url", out], ["remote.origin.uploadpack", dial]]],
  ["core.sshCommand", [["remote.origin.url", "ssh://host.invalid/x"], ["core.sshCommand", dial]]],
  ["core.gitProxy", [["remote.origin.url", "git://host.invalid/x"], ["core.gitProxy", dial]]],
  ["remote.origin.vcs", [["remote.origin.url", dial], ["remote.origin.vcs", "ext"], ["protocol.ext.allow", "always"]]],
  ["an ext:: address", [["remote.origin.url", `ext::${dial}`], ["protocol.ext.allow", "always"]]],
]) {
  const at = repository([["core.repositoryFormatVersion", "1"], ["extensions.partialClone", "origin"], ["remote.origin.promisor", "true"], ...config]);
  const lost = (...revs) => { for (const r of revs) { const o = run(at, "rev-parse", r); rmSync(join(at, ".git/objects", o.slice(0, 2), o.slice(2)), { force: true }); } };
  lost("HEAD^{tree}", "HEAD");
  check(`plain git runs ${name} for a missing object`, (await plain(at, ...REFS))[0]);
  check("the window's reads do not", await quiet(at, [LIST, REFS, FILES, BASE, STATUS]));
  process.env.GIT_NO_LAZY_FETCH = "0";
  const { exec } = await import(join(mod, "host.js"));
  const [seen] = await marks(at, () => exec("env", ["GIT_ALLOW_PROTOCOL=", "git", ...REFS], { cwd: at }));
  delete process.env.GIT_NO_LAZY_FETCH;
  check("nor with the older of the two settings alone", !seen);
  check("making a worktree asks first", (await checkoutPrograms({ cwd: at })).length > 0);
}

// what making a worktree runs, asked about first
const hook = (at) => writeFileSync(join(at, ".git/hooks/post-checkout"), readFileSync(program), { mode: 0o755 });
const hooks = join(out, "hooks");
mkdirSync(hooks);
writeFileSync(join(hooks, "post-checkout"), readFileSync(program), { mode: 0o755 });
for (const [name, config, own] of [
  ["filter.f.smudge", [["filter.f.smudge"]]],
  ["filter.f.process", [["filter.f.process"]]],
  ["core.hookspath", [["core.hooksPath", hooks]]],
  ["post-checkout", [], true],
]) {
  const at = repository(config);
  if (own) { mkdirSync(join(at, ".git/hooks"), { recursive: true }); hook(at); }
  const view = popup(at);
  Object.assign(view, { worktrees: [{ path: at, main: true }], rows: () => [{ kind: "add", branch: { name: "other", from: null }, title: "other" }] });
  let done;
  const enter = () => { view.runAt(0, { ...cx, spawn: (f) => { done = f(cx); } }); return done; };
  const [first] = await marks(at, enter);
  const tree = `${at}.worktrees/other`;
  check(`${name}: the first Enter asks`, !first && !existsSync(tree) && view.problem === `Press Enter again to create other and run this repository's ${name}`, view.problem);
  const [second] = await marks(at, enter);
  check("the second one makes the worktree and runs it", second && existsSync(tree) && view.closed);
}

{
  const at = repository();
  mkdirSync(join(at, "deep"));
  mkdirSync(join(at, ".git/hooks"), { recursive: true });
  check("a repository with none of these is not asked about", (await checkoutPrograms({ cwd: at })).length === 0);
  hook(at);
  const tree = join(out, "tree");
  await git(["worktree", "add", "--", tree, "other"], { cwd: at, fetch: true });
  check("its hooks are found from a folder inside it and from a worktree", (await Promise.all([join(at, "deep"), tree].map((cwd) => checkoutPrograms({ cwd })))).every((p) => p.join() === "post-checkout"));
  appendFileSync(globalConfig, `[core]\nhooksPath = ${hooks}\n`);
  check("hooks from the user's own config are not asked about", (await checkoutPrograms({ cwd: at })).length === 0);
  check("a folder git cannot read is", (await checkoutPrograms({ cwd: out })).join() === "programs" && (await readPrograms({ cwd: join(out, "gone") })).join() === "programs");

  const { branchPrograms } = await import(join(mod, "dactyl-git.js"));
  check("renaming a branch does not run a checkout hook", (await branchPrograms({ cwd: at })).length === 0);
  writeFileSync(join(at, ".git/hooks/reference-transaction"), readFileSync(program), { mode: 0o755 });
  writeFileSync(globalConfig, USER);
  check("but a repository's hook on branches is named", (await branchPrograms({ cwd: at })).join() === "reference-transaction");
  run(at, "config", "core.hooksPath", hooks);
  check("so is its own hooks folder", (await branchPrograms({ cwd: at })).join() === "core.hookspath");
}

{
  const own = (text, checkout) => ownPrograms(text.join("\0") + "\0", checkout).join();
  const lfs = ["global", "filter.lfs.process\ngit-lfs filter-process", "local", "core.sshcommand\nssh -i key"];
  check("ssh is asked about only where a checkout can fetch", own(lfs.slice(2), true) === "" && own(lfs, true) === "core.sshcommand" && own(lfs) === "");
  check("programs git-lfs itself would run count", own(["local", "lfs.extension.x.clean\nx", "local", "lfs.customtransfer.x.path\nx"], true) === "lfs.extension.x.clean,lfs.customtransfer.x.path");
  check("so do hooks named in config", own(["local", "hook.x.command\nx", "local", "hook.x.event\npost-checkout"], true) === "hook.x.command");
}

rmSync(out, { recursive: true, force: true });
finish();
