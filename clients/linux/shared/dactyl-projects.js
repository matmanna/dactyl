// which repository a session's folder is in, read from git's own files, and where a worktree goes in the sidebar
import { readTextFile, appHome, setShared, exec, spaces, machines } from "herdr";
import { comparable, isAbsolute, joinPath, native, normalize, splitPath, windowsPath } from "./dactyl-paths.js";
import { editJson } from "./dactyl-save.js";

const DEEPEST = 40;
const AGAIN = 30000;

// also null for a folder, and for a path through a file
const read = (path) => readTextFile(path).catch(() => null);
const REAL = 'cd -- "$1" && pwd -P';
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
    this.real = new Map();
  }

  // git writes a worktree's repository as its real path, a folder reached through a link does not say it
  async resolve(folder) {
    const found = await repositoryOf(folder);
    if (!found || windowsPath(folder)) return found;
    let key = this.real.get(found.key);
    if (key === undefined) {
      const r = await exec("sh", ["-c", REAL, "sh", found.key], { timeout: 5000 }).catch(() => null);
      key = r?.code === 0 ? r.stdout.replace(/\n$/, "") || found.key : found.key;
      this.real.set(found.key, key);
    }
    return { ...found, key };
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
        const found = await this.resolve(folder).catch(() => null);
        const changed = JSON.stringify(found) !== JSON.stringify(it.found);
        Object.assign(it, { found, at: Date.now(), asking: false });
        if (changed) cx.notify();
      });
    }
  }
}

// apart: sessions the person took out of their project. shut: projects whose worktrees are hidden.
// home: the group each repository's session was last seen in
export const projectsFile = () => `${appHome()}/dactyl/projects.json`;

export const readProjects = (text) => {
  const data = JSON.parse(text ?? "null");
  return { apart: data?.apart ?? {}, shut: data?.shut ?? {}, home: data?.home ?? {} };
};

// closed sessions are forgotten, once this computer's list is there to tell them by
function forgetClosed(apart) {
  if (!machines().some((m) => m.name === null && m.layout === "ready")) return;
  const open = new Set(spaces().map((s) => s.id));
  for (const id of Object.keys(apart)) if (!open.has(id)) delete apart[id];
}

export async function editProjects(change) {
  await editJson(projectsFile(), (data) => {
    const next = { ...data, apart: data?.apart ?? {}, shut: data?.shut ?? {}, home: data?.home ?? {} };
    change(next);
    forgetClosed(next.apart);
    return next;
  });
  setShared("dactyl.projects.rev", Date.now());
}

export function mark(map, key, on) {
  if (on) map[key] = true;
  else delete map[key];
}

// the first session of each repository that is its main checkout
function mainsOf(spaces, repoOf) {
  const mains = new Map();
  for (const s of spaces) {
    const r = repoOf(s);
    if (r && !r.linked && !mains.has(r.key)) mains.set(r.key, s);
  }
  return mains;
}

// undefined: no group of its own. "none" in the file: the person took it out of the one it followed
const ownGroup = (groups) => {
  const known = new Set(groups.list.map((g) => g.id));
  return (id) => (groups.of[id] === "none" ? null : known.has(groups.of[id]) ? groups.of[id] : undefined);
};

// shown: the group each session shows in. follows: for a worktree, the one it has without a group of its own,
// its repository's session's, which is kept while that session is closed or another takes its place
export function groupsOf(spaces, repoOf, groups, apart, home = {}) {
  const own = ownGroup(groups);
  const mains = mainsOf(spaces, repoOf);
  const known = new Set(groups.list.map((g) => g.id));
  const shown = new Map();
  const follows = new Map();
  for (const s of spaces) {
    const r = repoOf(s);
    let group = null;
    if (r?.linked && !apart[s.id]) {
      const main = mains.get(r.key);
      const kept = home[r.key];
      group = (main && own(main.id)) ?? (kept && kept.by !== main?.id && known.has(kept.group) ? kept.group : null);
      follows.set(s.id, group);
    }
    const mine = own(s.id);
    shown.set(s.id, mine === undefined ? group : mine);
  }
  return { shown, follows };
}

// home as it should now be, or null where nothing changed
export function remembered(spaces, repoOf, groups, home) {
  const own = ownGroup(groups);
  const mains = mainsOf(spaces, repoOf);
  const next = { ...home };
  for (const key of new Set(spaces.map(repoOf).filter((r) => r?.linked).map((r) => r.key))) {
    const main = mains.get(key);
    if (!main) continue;
    const group = own(main.id);
    if (group) next[key] = { group, by: main.id };
    else if (next[key]?.by === main.id) delete next[key];
  }
  return JSON.stringify(next) === JSON.stringify(home) ? null : next;
}

// a list as space.move leaves it: taken out, then put at the place counted from 1
export function moved(ids, id, index) {
  const out = ids.filter((x) => x !== id);
  out.splice(index - 1, 0, id);
  return out;
}

function mover(ids) {
  let order = ids;
  const moves = [];
  const pos = (id) => order.indexOf(id) + 1;
  const move = (id, index) => {
    if (pos(id) === index) return;
    moves.push({ id, index });
    order = moved(order, id, index);
  };
  return { moves, pos, move };
}

// the first session under a heading holds the project's place, so the next one takes it over
function handOver(unit, id, { pos, move }) {
  if (!unit.head && unit.kids[0] === id && unit.kids.length > 1) move(unit.kids[1], pos(id));
}

// what letting `from` go on `to` does, and where the line that says so is drawn. null: nothing.
// ids: this computer's sessions in stored order. about: for each, {repo, linked, apart, unit}
// unit: the rows that move as one, {head, kids, key, first, last}
export function dropPlan(from, to, ids, about) {
  const F = about.get(from);
  const T = about.get(to);
  if (!F?.unit || !T?.unit || from === to) return null;
  const own = F.unit;
  const unit = T.unit;
  const at = mover(ids);
  const { pos, move, moves } = at;
  if (unit === own && (own.head === from || own.head === to)) return null;
  if (F.linked && unit.key === F.repo && (unit.head === to || unit.kids.includes(to))) {
    const join = unit !== own;
    if (to === unit.head) {
      const last = Math.max(pos(to), ...unit.kids.map(pos));
      if (pos(from) < last) move(from, last);
      return { moves, join, line: { id: unit.last, edge: "bottom" } };
    }
    const down = pos(from) < pos(to);
    if (down && !join) handOver(own, from, at);
    if (!down || pos(from) < pos(to)) move(from, pos(to));
    return { moves, join, line: { id: to, edge: down ? "bottom" : "top" } };
  }
  // its repository's session can not be let go below a second one without losing its worktrees to it
  if (own.head === from && own.kids.length && T.repo === F.repo && !T.linked && pos(from) < pos(to)) return null;
  const anchor = unit.head ?? unit.kids[0];
  const down = pos(from) < pos(anchor);
  const leave = Boolean(F.linked && !F.apart);
  if (leave) handOver(own, from, at);
  move(from, pos(anchor));
  return { moves, leave, line: { id: down ? unit.last : unit.first, edge: down ? "bottom" : "top" } };
}

// the moves that put a worktree right after the project it leaves
export function outMoves(from, ids, about) {
  const unit = about.get(from)?.unit;
  if (!unit) return [];
  const at = mover(ids);
  const anchor = unit.head ?? unit.kids.find((id) => id !== from);
  if (!anchor) return [];
  handOver(unit, from, at);
  at.move(from, at.pos(from) < at.pos(anchor) ? at.pos(anchor) : at.pos(anchor) + 1);
  return at.moves;
}

// one section's sessions in order, each worktree moved into its project:
// {space, kids} for a session, {head, name, kids} where no session of the repository is there
export function nest(spaces, repoOf, apart) {
  const child = (s) => {
    const r = repoOf(s);
    return r?.linked && !apart[s.id] ? r : null;
  };
  const kids = Map.groupBy(spaces.filter(child), (s) => child(s).key);
  const mains = mainsOf(spaces, repoOf);
  const out = [];
  const headed = new Set();
  for (const s of spaces) {
    const c = child(s);
    if (!c) {
      const r = repoOf(s);
      const main = Boolean(r) && mains.get(r.key) === s;
      out.push({ space: s, key: main ? r.key : null, kids: (main && kids.get(r.key)) || [] });
    } else if (!mains.has(c.key) && !headed.has(c.key)) {
      headed.add(c.key);
      out.push({ head: c.key, key: c.key, name: c.name, kids: kids.get(c.key) });
    }
  }
  return out;
}
