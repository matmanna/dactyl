// which repository a session's folder is in, read from git's own files, and where a worktree goes in the sidebar
import { readTextFile, appHome, setShared } from "herdr";
import { comparable, isAbsolute, joinPath, native, normalize, splitPath, windowsPath } from "./dactyl-paths.js";
import { editJson } from "./dactyl-save.js";

const DEEPEST = 40;
const AGAIN = 30000;

// also null for a folder, and for a path through a file
const read = (path) => readTextFile(path).catch(() => null);
const first = (text) => text.split("\n")[0].replace(/\r$/, "");

function nameOf(repo) {
  const [folder, last] = splitPath(repo);
  const own = last === ".git" || last === ".bare" ? splitPath(folder)[1] : last;
  return own.replace(/\.git$/, "");
}

function above(folder) {
  const [up, last] = splitPath(folder);
  if (!last || (!up && folder === "/")) return null;
  return windowsPath(folder) ? (/^[A-Za-z]:$/.test(folder) ? null : native(up)) : up || "/";
}

// null: not in a repository, or it can not be read
export async function repositoryOf(folder) {
  const windows = windowsPath(folder);
  const full = (base, path) => normalize(native(isAbsolute(path, windows) ? path : joinPath(base, path)));
  const found = (repo, linked) => ({ key: windows ? comparable(repo) : repo, name: nameOf(repo), linked });
  let at = folder.length > 1 ? folder.replace(windows ? /[\\/]+$/ : /\/+$/, "") : folder;
  for (let i = 0; i < DEEPEST && at; i++) {
    const dot = joinPath(at, ".git");
    const file = await read(dot);
    if (file?.startsWith("gitdir: ")) {
      const dir = full(at, first(file).slice(8));
      // only a linked worktree's folder has this. a submodule's has none
      const common = await read(joinPath(dir, "commondir"));
      if (common !== null) return found(full(dir, first(common)), true);
      return (await read(joinPath(dir, "HEAD"))) === null ? null : found(dir, false);
    }
    if ((await read(joinPath(dot, "HEAD"))) !== null) return found(dot, false);
    at = above(at);
  }
  return null;
}

// looked up outside the draw and kept: a folder that is slow to answer only leaves its own session where it was
export class Repos {
  constructor() {
    this.kept = new Map();
  }

  of(folder) {
    return this.kept.get(folder)?.found ?? null;
  }

  look(folders, cx) {
    const now = Date.now();
    for (const folder of folders) {
      if (!folder) continue;
      const it = this.kept.get(folder) ?? { found: null, at: -AGAIN, asking: false };
      this.kept.set(folder, it);
      if (it.asking || now - it.at < AGAIN) continue;
      it.asking = true;
      cx.spawn(async (cx) => {
        const found = await repositoryOf(folder).catch(() => null);
        const changed = JSON.stringify(found) !== JSON.stringify(it.found);
        Object.assign(it, { found, at: Date.now(), asking: false });
        if (changed) cx.notify();
      });
    }
  }
}

// apart: sessions the person took out of their project. shut: projects whose worktrees are hidden
export const projectsFile = () => `${appHome()}/dactyl/projects.json`;

export const readProjects = (text) => {
  const data = JSON.parse(text ?? "null");
  return { apart: data?.apart ?? {}, shut: data?.shut ?? {} };
};

export async function editProjects(change) {
  await editJson(projectsFile(), (data) => {
    const next = { ...data, apart: data?.apart ?? {}, shut: data?.shut ?? {} };
    change(next);
    return next;
  });
  setShared("dactyl.projects.rev", Date.now());
}

export function mark(map, key, on) {
  if (on) map[key] = true;
  else delete map[key];
}

// the group each session shows in: its own, or for a worktree without one, its repository's session's
export function groupsOf(spaces, repoOf, groups, apart) {
  const known = new Set(groups.list.map((g) => g.id));
  const own = (s) => (known.has(groups.of[s.id]) ? groups.of[s.id] : null);
  const mains = new Map();
  for (const s of spaces) {
    const r = repoOf(s);
    if (r && !r.linked && !mains.has(r.key)) mains.set(r.key, s);
  }
  return new Map(spaces.map((s) => {
    const r = repoOf(s);
    const main = r?.linked && !apart[s.id] ? mains.get(r.key) : null;
    return [s.id, own(s) ?? (main ? own(main) : null)];
  }));
}

// one section's sessions in order, each worktree moved into its project:
// {space, kids} for a session, {head, name, kids} where no session of the repository is there
export function nest(spaces, repoOf, apart) {
  const child = (s) => {
    const r = repoOf(s);
    return r?.linked && !apart[s.id] ? r : null;
  };
  const kids = Map.groupBy(spaces.filter(child), (s) => child(s).key);
  const mains = new Map();
  for (const s of spaces) {
    const r = repoOf(s);
    if (r && !r.linked && kids.has(r.key) && !mains.has(r.key)) mains.set(r.key, s);
  }
  const out = [];
  const headed = new Set();
  for (const s of spaces) {
    const c = child(s);
    if (!c) {
      const r = repoOf(s);
      const main = Boolean(r) && mains.get(r.key) === s;
      out.push({ space: s, key: main ? r.key : null, kids: main ? kids.get(r.key) : [] });
    } else if (!mains.has(c.key) && !headed.has(c.key)) {
      headed.add(c.key);
      out.push({ head: c.key, key: c.key, name: c.name, kids: kids.get(c.key) });
    }
  }
  return out;
}
