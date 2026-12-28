// renaming and deleting a worktree, with the sessions in it
import { run, exec, spaces, panes } from "herdr";
import { parseWorktrees, sessionsIn, gitError } from "./dactyl-worktrees.js";
import { git } from "./dactyl-git.js";

const listed = async (at) => parseWorktrees((await git(["worktree", "list", "--porcelain"], at)).stdout);

// commits that no other branch, tag or remote has, or null when git cannot tell
export async function onlyHere({ commit, branch }, at) {
  const r = await git(["rev-list", "--count", commit, "--not", ...(branch ? [`--exclude=${branch}`] : []), "--branches", "--tags", "--remotes"], at);
  return r.code === 0 ? Number(r.stdout) : null;
}

export async function removeWorktree({ path, main, machine, branch, withBranch }) {
  const at = { cwd: main, on: machine, timeout: 120000 };
  const all = await listed(at);
  const inside = sessionsIn(all, path, spaces(), machine, panes());
  const done = await git(["worktree", "remove", "--", path], at);
  if (done.code !== 0) throw new Error(gitError(done));
  for (const s of inside) run("space.close", { id: s.id, confirmed: true });
  if (!withBranch) return;
  const commit = all.find((w) => w.path === path)?.commit;
  if (await onlyHere({ commit, branch }, at) !== 0) throw new Error(`The worktree is deleted. Its branch ${branch} stays, because it has commits that are nowhere else.`);
  const gone = await git(["branch", "-D", "--", branch], at);
  if (gone.code !== 0) throw new Error(`The worktree is deleted. Its branch ${branch} stays: ${gitError(gone)}`);
}

// the core looks at its terminals' folders twice a second, and until then they seem to be in none
async function settled(path, cx) {
  const old = (p) => p.cwd === path || p.cwd?.startsWith(`${path}/`);
  for (let i = 0; i < 40 && panes().some(old); i++) await cx.sleep(50);
}

export async function renameWorktree({ path, to, main, machine, branch, name }, cx) {
  const at = { cwd: main, on: machine, timeout: 120000 };
  const inside = sessionsIn(await listed(at), path, spaces(), machine, panes());
  const move = (from, into) => git(["worktree", "move", "--", from, into], at);
  if (to !== path) {
    // git moves into a folder that is already there
    const free = await exec("sh", ["-c", '[ ! -e "$1" ] && [ ! -L "$1" ]', "sh", to], at);
    if (free.code !== 0) throw new Error(`There is already a folder called ${to.split("/").pop()}`);
    const moved = await move(path, to);
    if (moved.code !== 0) throw new Error(gitError(moved));
  }
  const done = await git(["branch", "-m", "--", branch, name], at);
  if (done.code !== 0) {
    const back = to === path || (await move(to, path)).code === 0;
    throw new Error(back ? gitError(done) : `Its folder is now ${to.split("/").pop()}, but the branch kept its name: ${gitError(done)}`);
  }
  for (const s of inside) if (s.named && s.name === branch) run("space.rename", { id: s.id, name });
  if (to !== path && !machine) await settled(path, cx);
}
