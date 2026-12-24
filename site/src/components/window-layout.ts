export type Side = 'left' | 'right' | 'top' | 'bottom';
export type Tree = string | { dir: 'row' | 'col'; ratio: number; a: Tree; b: Tree };
export type Rect = { x: number; y: number; w: number; h: number };
export type Divider = Rect & { path: string; dir: 'row' | 'col'; ratio: number };

export const MIN_RATIO = 0.15;

export function leaves(tree: Tree | null): string[] {
  if (tree === null) return [];
  return typeof tree === 'string' ? [tree] : [...leaves(tree.a), ...leaves(tree.b)];
}

export function insert(tree: Tree | null, target: string, side: Side, id: string): Tree {
  if (tree === null) return id;
  if (typeof tree === 'string') {
    if (tree !== target) return tree;
    const first = side === 'left' || side === 'top';
    const dir = side === 'left' || side === 'right' ? 'row' : 'col';
    return { dir, ratio: 0.5, a: first ? id : tree, b: first ? tree : id };
  }
  return { ...tree, a: insert(tree.a, target, side, id), b: insert(tree.b, target, side, id) };
}

export function remove(tree: Tree | null, id: string): Tree | null {
  if (tree === null || tree === id) return null;
  if (typeof tree === 'string') return tree;
  const a = remove(tree.a, id);
  const b = remove(tree.b, id);
  if (a === null) return b;
  if (b === null) return a;
  return { ...tree, a, b };
}

export function swap(tree: Tree, one: string, two: string): Tree {
  if (typeof tree === 'string') return tree === one ? two : tree === two ? one : tree;
  return { ...tree, a: swap(tree.a, one, two), b: swap(tree.b, one, two) };
}

export function move(tree: Tree, id: string, target: string, side: Side | 'center'): Tree {
  if (id === target) return tree;
  if (side === 'center') return swap(tree, id, target);
  return insert(remove(tree, id), target, side, id);
}

export function setRatio(tree: Tree, path: string, ratio: number): Tree {
  if (typeof tree === 'string') return tree;
  if (path === '') return { ...tree, ratio: Math.min(1 - MIN_RATIO, Math.max(MIN_RATIO, ratio)) };
  const key = path[0] as 'a' | 'b';
  return { ...tree, [key]: setRatio(tree[key], path.slice(1), ratio) };
}

// fractions of the window; stacked puts every split top to bottom, for narrow screens
export function place(tree: Tree | null, stacked = false) {
  const panes: Record<string, Rect> = {};
  const dividers: Divider[] = [];
  const walk = (node: Tree, r: Rect, path: string) => {
    if (typeof node === 'string') {
      panes[node] = r;
      return;
    }
    const dir = stacked ? 'col' : node.dir;
    const { ratio } = node;
    dividers.push({ ...r, path, dir, ratio });
    if (dir === 'row') {
      walk(node.a, { ...r, w: r.w * ratio }, `${path}a`);
      walk(node.b, { ...r, x: r.x + r.w * ratio, w: r.w * (1 - ratio) }, `${path}b`);
    } else {
      walk(node.a, { ...r, h: r.h * ratio }, `${path}a`);
      walk(node.b, { ...r, y: r.y + r.h * ratio, h: r.h * (1 - ratio) }, `${path}b`);
    }
  };
  if (tree !== null) walk(tree, { x: 0, y: 0, w: 1, h: 1 }, '');
  return { panes, dividers };
}

export function zoneAt(r: Rect, x: number, y: number, stacked = false): Side | 'center' {
  const dx = (x - r.x) / r.w - 0.5;
  const dy = (y - r.y) / r.h - 0.5;
  if (Math.abs(dx) < 0.2 && Math.abs(dy) < 0.2) return 'center';
  if (stacked || Math.abs(dy) > Math.abs(dx)) return dy < 0 ? 'top' : 'bottom';
  return dx < 0 ? 'left' : 'right';
}

export function zoneRect(r: Rect, zone: Side | 'center'): Rect {
  if (zone === 'left') return { ...r, w: r.w / 2 };
  if (zone === 'right') return { ...r, x: r.x + r.w / 2, w: r.w / 2 };
  if (zone === 'top') return { ...r, h: r.h / 2 };
  if (zone === 'bottom') return { ...r, y: r.y + r.h / 2, h: r.h / 2 };
  return r;
}
