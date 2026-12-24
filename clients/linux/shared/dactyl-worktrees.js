export const REMOVE = "dactyl.worktree.remove";

const lines = (text) => String(text ?? "").split("\n").filter(Boolean);

// git worktree list --porcelain: the main worktree is always first
export function parseWorktrees(text) {
  return String(text ?? "").split("\n\n").map((block) => {
    const w = { path: "", branch: null, head: "", bare: false, locked: false, missing: false };
    for (const line of lines(block)) {
      const cut = line.indexOf(" ");
      const key = cut < 0 ? line : line.slice(0, cut);
      const value = cut < 0 ? "" : line.slice(cut + 1);
      if (key === "worktree") w.path = value;
      else if (key === "HEAD") w.head = value.slice(0, 7);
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

export function addArgs({ name, from, fresh }, path) {
  if (fresh) return ["worktree", "add", "-b", name, "--", path];
  return from ? ["worktree", "add", "--track", "-b", name, "--", path, from] : ["worktree", "add", "--", path, name];
}

export function worktreeAt(worktrees, folder) {
  const holds = (w) => folder === w.path || String(folder ?? "").startsWith(`${w.path}/`);
  return worktrees.filter((w) => !w.bare && holds(w)).sort((a, b) => b.path.length - a.path.length)[0] ?? null;
}

export function sessionsIn(worktrees, path, spaces, machine) {
  return spaces.filter((s) => (s.machine ?? null) === (machine ?? null) && worktreeAt(worktrees, s.folder)?.path === path);
}

export const titleOf = (w) => w.branch ?? (w.head ? `detached at ${w.head}` : w.path.split("/").pop());

export const changes = (status) => lines(status).length;

export function gitError(result) {
  const said = lines(result?.stderr).filter((l) => /^(fatal|error):/.test(l)).pop() ?? lines(result?.stderr).pop();
  return (said ?? "git failed").replace(/^(fatal|error):\s*/, "");
}
