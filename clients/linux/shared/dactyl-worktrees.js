// the list hands renames and deletes to the top bar, which outlives it
export const START = "dactyl.worktrees.start";
export const JOB = "dactyl.worktree.job";
export const DONE = "dactyl.worktree.done";
export const WATCHED = "dactyl.worktree.watched";

const lines = (text) => String(text ?? "").split("\n").filter(Boolean);

// git worktree list --porcelain: the main worktree is always first
export function parseWorktrees(text) {
  return String(text ?? "").split("\n\n").map((block) => {
    const w = { path: "", branch: null, head: "", commit: "", bare: false, locked: false, missing: false };
    for (const line of lines(block)) {
      const cut = line.indexOf(" ");
      const key = cut < 0 ? line : line.slice(0, cut);
      const value = cut < 0 ? "" : line.slice(cut + 1);
      if (key === "worktree") w.path = value;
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
    if (at === "~" || at.startsWith("~/")) return home + at.slice(1);
    return at.startsWith("/") ? at : "";
  } catch {
    return "";
  }
}

// beside the repository, or in <base>/<repository> when a folder is set
export function folderFor(main, branch, base) {
  const at = main.replace(/\/\.git$/, "").replace(/\/+$/, "");
  const cut = at.lastIndexOf("/");
  const repo = at.slice(cut + 1).replace(/\.git$/, "");
  const root = String(base ?? "").trim().replace(/\/+$/, "");
  const parent = !root ? `${at.slice(0, cut)}/${repo}.worktrees` : `${root.startsWith("/") ? root : `${at}/${root}`}/${repo}`;
  return `${parent}/${branch.replace(/\//g, "-")}`;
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
  const cut = path.lastIndexOf("/");
  return path.slice(cut + 1) === old.replace(/\//g, "-") ? `${path.slice(0, cut)}/${name.replace(/\//g, "-")}` : path;
}

export function addArgs({ name, from, fresh }, path) {
  if (fresh) return ["worktree", "add", "-b", name, "--", path];
  return from ? ["worktree", "add", "--track", "-b", name, "--", path, from] : ["worktree", "add", "--", path, name];
}

export function worktreeAt(worktrees, folder) {
  const holds = (w) => folder === w.path || String(folder ?? "").startsWith(`${w.path}/`);
  return worktrees.filter((w) => !w.bare && holds(w)).sort((a, b) => b.path.length - a.path.length)[0] ?? null;
}

// where a session's panes are now comes before the folder it started in, which a rename leaves behind
export function sessionsIn(worktrees, path, spaces, machine, panes = []) {
  const place = (s) => {
    const tabs = new Set((s.tabs ?? []).map((t) => t.id));
    return [...panes.filter((p) => tabs.has(p.tab)).map((p) => p.cwd), s.folder].map((at) => worktreeAt(worktrees, at)).find(Boolean);
  };
  return spaces.filter((s) => (s.machine ?? null) === (machine ?? null) && place(s)?.path === path);
}

export const titleOf = (w) => w.branch ?? (w.head ? `detached at ${w.head}` : w.path.split("/").pop());

export const changes = (status) => lines(status).length;

const SAID = [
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
