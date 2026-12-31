// renaming and deleting a worktree, with the sessions in it
import { run, exec, spaces, panes, terminals } from "herdr";
import { parseWorktrees, sessionsIn, gitError } from "./dactyl-worktrees.js";
import { git, STATUS } from "./dactyl-git.js";
import { onWindows, kindOf } from "./dactyl-host.js";
import { folderName } from "./dactyl-bar.js";
import { within } from "./dactyl-paths.js";

const listed = async (at) => parseWorktrees((await git(["worktree", "list", "--porcelain"], at)).stdout);

// commits that no other branch, tag or remote has, or null when git cannot tell
export async function onlyHere({ commit, branch }, at) {
  const r = await git(["rev-list", "--count", commit, "--not", ...(branch ? [`--exclude=${branch}`] : []), "--branches", "--tags", "--remotes"], at);
  return r.code === 0 ? Number(r.stdout) : null;
}

const close = (sessions) => { for (const s of sessions) run("space.close", { id: s.id, confirmed: true }); };

// windows keeps a folder that a program was started in. git empties it first and fails then, so there the sessions go before
async function leave(path, sessions, at, cx) {
  if ((await kindOf(path)) === "folder") {
    const left = await git(STATUS, { ...at, cwd: path });
    if (left.code !== 0) throw new Error(gitError(left));
    if (left.stdout) throw new Error("It has changes that are not committed");
  }
  const tabs = new Set(sessions.flatMap((s) => (s.tabs ?? []).map((t) => t.id)));
  const own = new Set(panes().filter((p) => p.terminal && tabs.has(p.tab)).map((p) => p.terminal));
  close(sessions);
  for (let i = 0; i < 100 && terminals().some((t) => own.has(t.address) && t.state === "live"); i++) await cx.sleep(50);
  if (own.size) await cx.sleep(300);
}

export async function removeWorktree({ path, main, machine, branch, withBranch }, cx) {
  const at = { cwd: main, on: machine, timeout: 120000 };
  const all = await listed(at);
  const inside = sessionsIn(all, path, spaces(), machine, panes());
  const windows = onWindows(machine);
  if (windows) await leave(path, inside, at, cx);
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
  if (onWindows(at.on)) return !["file", "folder"].includes(await kindOf(path));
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
