// renaming and deleting a worktree, with the sessions in it
import { run, exec, spaces, panes, terminals, focused, setShared } from "herdr";
import { START, parseWorktrees, worktreeAt, sessionsIn, gitError } from "./dactyl-worktrees.js";
import { git } from "./dactyl-git.js";
import { onWindows, kindOf } from "./dactyl-host.js";
import { folderName } from "./dactyl-bar.js";
import { within, samePath, joinPath } from "./dactyl-paths.js";

const listed = async (at) => parseWorktrees((await git(["worktree", "list", "--porcelain"], at)).stdout, onWindows(at.on));

// space: the session to act on, when it is not the shown one
export function openWorktrees(verb = "", space = null) {
  setShared(START, verb || space ? { verb, space, at: Date.now() } : null);
  run("mod.open", { name: "dactyl-worktrees" });
}

// where a session is now: its focused pane, or the first one of the tab it shows
export function placeOf(space, f = focused()) {
  const all = panes();
  const tab = space?.tabs?.find((t) => t.active)?.id;
  const mine = f && (!space || f.space === space.id);
  const pane = all.find((p) => (mine ? p.pane === f.pane : p.tab === tab && p.cwd));
  const cwd = (mine && f.cwd) || pane?.cwd;
  return cwd ? { cwd, branch: pane?.branch ?? null } : { cwd: space?.folder ?? "", branch: space?.branch ?? null };
}

// the repository's worktrees and the one that holds the folder, or null outside a repository
export async function worktreesOf(cwd, on) {
  if (!cwd) return null;
  const r = await git(["worktree", "list", "--porcelain"], { cwd, on, timeout: 8000 });
  if (r.code !== 0) return null;
  const worktrees = parseWorktrees(r.stdout, onWindows(on));
  return { worktrees, mine: worktreeAt(worktrees, cwd) };
}

// commits that no other branch, tag or remote has, or null when git cannot tell
export async function onlyHere({ commit, branch }, at) {
  const r = await git(["rev-list", "--count", commit, "--not", ...(branch ? [`--exclude=${branch}`] : []), "--branches", "--tags", "--remotes"], at);
  return r.code === 0 ? Number(r.stdout) : null;
}

const close = (sessions) => { for (const s of sessions) run("space.close", { id: s.id, confirmed: true }); };

const SUBMODULES = "It has submodules, and git cannot move or delete a worktree with those";

// all that git worktree remove refuses for, in its order (remove_worktree in git's builtin/worktree.c). no answer is a no too
async function removable(worktree, at) {
  if (!worktree) throw new Error("Git does not list this worktree");
  const { path } = worktree;
  if (worktree.main) throw new Error("The main worktree cannot be deleted");
  if (worktree.locked) throw new Error("This worktree is locked");
  const kind = await kindOf(path);
  if (kind === null) return;
  if (kind !== "folder") throw new Error("Its folder cannot be read");
  const read = async (args, cwd = path) => {
    const r = await git(args, { ...at, cwd });
    if (r.code !== 0) throw new Error(gitError(r));
    if (/could not open|permission denied/i.test(r.stderr)) throw new Error("Git cannot read all of its folder");
    return r.stdout;
  };
  const FULL = ["rev-parse", "--path-format=absolute", "--git-common-dir"];
  const [[common], [own, modules, up]] = (await Promise.all([read(FULL, at.cwd), read([...FULL, "--git-path", "modules", "--show-cdup"])])).map((text) => text.split("\n"));
  if (up || !samePath(common, own)) throw new Error("Its folder is no longer this worktree");
  if ((await kindOf(modules)) !== null) throw new Error(SUBMODULES);
  // a submodule that was never checked out is no hindrance
  const list = async (format) => {
    const text = await read(["ls-files", "-z", `--format=${format}`]);
    if (text && !text.endsWith("\0")) throw new Error("Its files are too many to check");
    return text.split("\0");
  };
  if ((await list("%(objectmode)")).includes("160000")) {
    const inside = (await list("%(objectmode) %(path)")).filter((x) => x.startsWith("160000 ")).map((x) => joinPath(path, `${x.slice(7)}/.git`));
    if ((await Promise.all(inside.map(kindOf))).some((k) => k !== null)) throw new Error(SUBMODULES);
  }
  if (await read(["status", "--porcelain", "--ignore-submodules=none"])) throw new Error("It has changes that are not committed");
}

// windows keeps a folder that a program was started in. git empties it first and fails then, so there the sessions go before
async function leave(worktree, sessions, at, cx) {
  await removable(worktree, at);
  const tabs = new Set(sessions.flatMap((s) => (s.tabs ?? []).map((t) => t.id)));
  const own = new Set(panes().filter((p) => p.terminal && tabs.has(p.tab)).map((p) => p.terminal));
  const running = () => terminals().some((t) => own.has(t.address) && t.state === "live");
  close(sessions);
  for (let i = 0; i < 100 && running(); i++) await cx.sleep(50);
  if (running()) throw new Error("A program in its session did not end, so its folder stays");
  if (own.size) await cx.sleep(300);
}

export async function removeWorktree({ path, main, machine, branch, withBranch }, cx) {
  const at = { cwd: main, on: machine, timeout: 120000 };
  const all = await listed(at);
  const inside = sessionsIn(all, path, spaces(), machine, panes());
  const windows = onWindows(machine);
  if (windows) await leave(all.find((w) => w.path === path), inside, at, cx);
  const done = await git(["worktree", "remove", "--", path], at);
  if (done.code !== 0) throw new Error(gitError(done));
  if (!windows) close(inside);
  if (!withBranch) return;
  const commit = all.find((w) => w.path === path)?.commit;
  if (await onlyHere({ commit, branch }, at) !== 0) throw new Error(`The worktree is deleted. Its branch ${branch} stays, because it has commits that are nowhere else.`);
  const gone = await git(["branch", "-D", "--", branch], at);
  if (gone.code !== 0) throw new Error(`The worktree is deleted. Its branch ${branch} stays: ${gitError(gone)}`);
}

// the core looks at its terminals' folders twice a second, and until then they seem to be in none
async function settled(path, cx) {
  for (let i = 0; i < 40 && panes().some((p) => within(path, p.cwd)); i++) await cx.sleep(50);
}

async function isFree(path, at) {
  if (onWindows(at.on)) return (await kindOf(path)) === null;
  return (await exec("sh", ["-c", '[ ! -e "$1" ] && [ ! -L "$1" ]', "sh", path], at)).code === 0;
}

export async function renameWorktree({ path, to, main, machine, branch, name }, cx) {
  const at = { cwd: main, on: machine, timeout: 120000 };
  const inside = sessionsIn(await listed(at), path, spaces(), machine, panes());
  const move = (from, into) => git(["worktree", "move", "--", from, into], at);
  if (to !== path) {
    // git moves into a folder that is already there
    if (!(await isFree(to, at))) throw new Error(`There is already a folder called ${folderName(to)}`);
    const moved = await move(path, to);
    if (moved.code !== 0) throw new Error(onWindows(machine) && /Permission denied/.test(moved.stderr) ? "Its folder is in use. Close the session in it first." : gitError(moved));
  }
  const done = await git(["branch", "-m", "--", branch, name], at);
  if (done.code !== 0) {
    const back = to === path || (await move(to, path)).code === 0;
    throw new Error(back ? gitError(done) : `Its folder is now ${folderName(to)}, but the branch kept its name: ${gitError(done)}`);
  }
  for (const s of inside) if (s.named && s.name === branch) run("space.rename", { id: s.id, name });
  if (to !== path && !machine) await settled(path, cx);
}
