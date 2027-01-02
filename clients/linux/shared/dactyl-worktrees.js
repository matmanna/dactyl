import { folderName } from "./dactyl-bar.js";
import { windowsPath, backslashed, comparable, isAbsolute, splitPath, within } from "./dactyl-paths.js";

// the list hands renames and deletes to the top bar, which outlives it
export const START = "dactyl.worktrees.start";
export const JOB = "dactyl.worktree.job";
export const DONE = "dactyl.worktree.done";
export const WATCHED = "dactyl.worktree.watched";

const lines = (text) => String(text ?? "").split("\n").filter(Boolean);

// git for windows writes C:/ and //server/
export const gitPath = (path, windows) => (windows && /^([A-Za-z]:|\/)\//.test(path) ? backslashed(path) : path);

// git worktree list --porcelain: the main worktree is always first
export function parseWorktrees(text, windows = false) {
  return String(text ?? "").split("\n\n").map((block) => {
    const w = { path: "", branch: null, head: "", commit: "", bare: false, locked: false, missing: false };
    for (const line of lines(block)) {
      const cut = line.indexOf(" ");
      const key = cut < 0 ? line : line.slice(0, cut);
      const value = cut < 0 ? "" : line.slice(cut + 1);
      if (key === "worktree") w.path = gitPath(value, windows);
      else if (key === "HEAD") { w.commit = value; w.head = value.slice(0, 7); }
      else if (key === "branch") w.branch = value.replace(/^refs\/heads\//, "");
      else if (key === "bare") w.bare = true;
      else if (key === "locked") w.locked = true;
      else if (key === "prunable") w.missing = true;
    }
    return w;
  }).filter((w) => w.path).map((w, i) => ({ ...w, main: i === 0 }));
}

// for-each-ref --format=%(refname) refs/heads refs/remotes: local names, then remote ones with no local branch
export function parseBranches(text) {
  const refs = lines(text);
  const local = refs.filter((r) => r.startsWith("refs/heads/")).map((r) => r.slice(11));
  const seen = new Set(local);
  const out = local.map((name) => ({ name, from: null }));
  for (const ref of refs) {
    if (!ref.startsWith("refs/remotes/")) continue;
    const from = ref.slice(13);
    const name = from.slice(from.indexOf("/") + 1);
    if (name === "HEAD" || seen.has(name)) continue;
    seen.add(name);
    out.push({ name, from });
  }
  return out;
}

// git check-ref-format's rules for a branch
export function validBranch(name) {
  const s = String(name ?? "");
  if (!s || s === "@" || s === "HEAD" || s.startsWith("-") || s.endsWith(".")) return false;
  if (/[\x00-\x20\x7f~^:?*[\\]|\.\.|@\{|\/\//.test(s) || s.startsWith("/") || s.endsWith("/")) return false;
  return s.split("/").every((part) => !part.startsWith(".") && !part.endsWith(".lock"));
}

// settings.json's worktrees.directory, for when git's dactyl.worktrees is not set
export function settingBase(text, home) {
  try {
    const at = JSON.parse(text ?? "{}").worktrees.directory.trim();
    const windows = windowsPath(home);
    if (at === "~" || at.startsWith("~/") || (windows && at.startsWith("~\\"))) return home + at.slice(1);
    return isAbsolute(at, windows) ? at : "";
  } catch {
    return "";
  }
}

// the same setting, for the folder to come from the person's worktrunk. no path is written like this
export const WORKTRUNK = "worktrunk";
export function usesWorktrunk(text) {
  try {
    return JSON.parse(text ?? "{}").worktrees.directory === WORKTRUNK;
  } catch {
    return false;
  }
}

// the name goes inside a template's quoted text. with none of these it cannot end that text or start anything of its own
export const worktrunkTemplate = (branch) => (/['"{}\\\x00-\x1f\x7f]/.test(branch) ? null : `{{ expected_worktree_path_of_branch('${branch}') }}`);

// a drive, or a share of another computer
const TOP = /^([A-Za-z]:|[\\/]{2}[^\\/]+[\\/][^\\/]+)$/;

// beside the repository, or in <base>/<repository> when a folder is set. nothing is beside the top of a drive
export function folderFor(main, branch, base) {
  const windows = windowsPath(main);
  const ends = windows ? /[\\/]+$/ : /\/+$/;
  const at = main.replace(windows ? /[\\/]\.git$/ : /\/\.git$/, "").replace(ends, "");
  const top = windows && TOP.test(at);
  const [folder, last] = top ? [at, ""] : splitPath(at);
  const repo = top ? at.replace(/:$/, "").split(/[\\/]/).pop() : last.replace(/\.git$/, "");
  const set = String(base ?? "").trim();
  const root = (windows ? backslashed(set) : set).replace(ends, "");
  const full = isAbsolute(windows ? `${root}\\` : root, windows);
  const parent = !root ? `${folder}/${top ? "" : repo}.worktrees` : `${full ? root : `${at}/${root}`}/${repo}`;
  const path = `${parent}/${branch.replace(/\//g, "-")}`;
  return windows ? backslashed(path) : path;
}

// git keeps branches as files, so a branch cannot also be the start of another's name
export function nameProblem(name, branches, old = null) {
  if (!validBranch(name)) return "Git does not take that as a branch name";
  const others = branches.filter((b) => b !== old);
  if (others.includes(name)) return `There is already a branch called ${name}`;
  const hit = others.find((b) => b.startsWith(`${name}/`) || name.startsWith(`${b}/`));
  return hit ? `The branch ${hit} is in the way of that name` : "";
}

// a folder named after its branch gets the new name, any other stays where it is
export function folderAfter(path, old, name) {
  const [folder, last] = splitPath(path);
  if (last !== old.replace(/\//g, "-")) return path;
  const to = `${folder}/${name.replace(/\//g, "-")}`;
  return windowsPath(path) ? backslashed(to) : to;
}

export function addArgs({ name, from, fresh }, path) {
  if (fresh) return ["worktree", "add", "-b", name, "--", path];
  return from ? ["worktree", "add", "--track", "-b", name, "--", path, from] : ["worktree", "add", "--", path, name];
}

export function worktreeAt(worktrees, folder) {
  return worktrees.filter((w) => !w.bare && within(w.path, folder)).sort((a, b) => b.path.length - a.path.length)[0] ?? null;
}

// worktreeAt for many folders: one look-up for each folder level instead of a look at every worktree
function finder(worktrees) {
  const windows = worktrees.some((w) => !w.bare && windowsPath(w.path));
  const sep = windows ? "\\" : "/";
  const key = (path) => (windows ? comparable(path) : path);
  const found = new Map(worktrees.filter((w) => !w.bare).map((w) => [key(w.path).replace(windows ? /\\+$/ : /\/+$/, ""), w]));
  return (folder) => {
    for (let at = folder ? key(folder) : null; at !== null;) {
      const w = found.get(at);
      if (w) return w;
      const cut = at.lastIndexOf(sep);
      at = cut < 0 ? null : at.slice(0, cut);
    }
    return null;
  };
}

// where a session's panes are now comes before the folder it started in, which a rename leaves behind
export function sessionsByWorktree(worktrees, spaces, machine, panes = []) {
  const at = finder(worktrees);
  const here = spaces.filter((s) => (s.machine ?? null) === (machine ?? null));
  const owner = new Map(here.flatMap((s) => (s.tabs ?? []).map((t) => [t.id, s])));
  const cwds = new Map(here.map((s) => [s, []]));
  for (const p of panes) cwds.get(owner.get(p.tab))?.push(p.cwd);
  const out = new Map();
  for (const s of here) {
    let w = null;
    for (const cwd of [...cwds.get(s), s.folder]) if ((w = at(cwd))) break;
    if (w) (out.get(w.path) ?? out.set(w.path, []).get(w.path)).push(s);
  }
  return out;
}

export const sessionsIn = (worktrees, path, spaces, machine, panes) => sessionsByWorktree(worktrees, spaces, machine, panes).get(path) ?? [];

export function renameRefusal(w, worktrees) {
  if (w.main) return "The main worktree keeps its name";
  if (!w.branch) return "It has no branch to rename";
  if (w.missing) return "Its folder is gone";
  if (w.locked) return "This worktree is locked";
  const nested = folderAfter(w.path, w.branch, "") !== w.path && nestedIn(w, worktrees);
  if (nested) return nested;
  return worktrees.filter((x) => x.branch === w.branch).length > 1 ? `${w.branch} is checked out in another worktree too` : "";
}

// git moves or deletes a worktree with whatever lies in the folders it ignores
export function nestedIn(w, worktrees) {
  const inside = worktrees.filter((x) => x.path !== w.path && !x.missing && within(w.path, x.path));
  if (!inside.length) return "";
  return inside.every((x) => x.away) ? "A worktree inside its folder is locked, and that one's folder is not there" : "Another worktree is inside its folder";
}

export function deleteRefusal(w, worktrees, here = false, changed = 0) {
  if (w.main) return "The main worktree cannot be deleted";
  if (here) return "This session is in that worktree. Switch to another one first.";
  if (w.locked) return "This worktree is locked";
  const nested = nestedIn(w, worktrees);
  if (nested) return nested;
  return changed ? `Commit or discard its ${changed === 1 ? "change" : `${changed} changes`} first` : "";
}

export const titleOf = (w) => w.branch ?? (w.head ? `detached at ${w.head}` : folderName(w.path));

export const changes = (status) => lines(status).length;

const SAID = [
  [/^env: \W?git\W?: /m, "Git is not installed"],
  [/contains modified or untracked files/, "It has changes that are not committed"],
  [/containing submodules cannot be/, "It has submodules, and git cannot move or delete a worktree with those"],
  [/a locked working tree/, "This worktree is locked"],
];

export function gitError(result) {
  const plain = SAID.find(([said]) => said.test(result?.stderr ?? ""));
  if (plain) return plain[1];
  const said = lines(result?.stderr).filter((l) => /^(fatal|error):/.test(l)).pop() ?? lines(result?.stderr).pop();
  return (said ?? "git failed").replace(/^(fatal|error):\s*/, "");
}
