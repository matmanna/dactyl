import { folderName } from "./dactyl-bar.js";

export const MAX_UNDO = 20;

const clean = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== ""));

export function snapshot(spaceList, paneList, terminalList, machineList = []) {
  const argv = new Map((terminalList ?? []).map((t) => [t.address, Array.isArray(t.argv) ? t.argv : null]));
  const inTab = Map.groupBy((paneList ?? []).filter((p) => !p.mod && p.terminal), (p) => p.tab);
  const spaces = new Map();
  const tabs = new Map();
  for (const s of spaceList ?? []) {
    const ids = [];
    for (const tab of s.tabs ?? []) {
      const panes = (inTab.get(tab.id) ?? [])
        .map((p) => ({ pane: p.pane, terminal: p.terminal, cwd: p.cwd ?? null, name: p.name ?? null, shell: Boolean(p.program?.shell), argv: argv.get(p.terminal) ?? null }));
      tabs.set(tab.id, { id: tab.id, space: s.id, name: tab.name, named: Boolean(tab.named), panes });
      ids.push(tab.id);
    }
    spaces.set(s.id, { id: s.id, name: s.name, named: Boolean(s.named), folder: s.folder, machine: s.machine ?? null, tabs: ids });
  }
  const ready = (machineList ?? []).every((m) => m.layout === "ready");
  return { spaces, tabs, ready, paneIds: new Set((paneList ?? []).map((p) => p.pane)) };
}

function pick(tab) {
  return { name: tab.named ? tab.name : null, panes: tab.panes.map(({ cwd, name, shell, argv, terminal }) => ({ cwd, name, shell, argv, terminal })) };
}

export function diffClosed(prev, next) {
  if (!prev || !next || !prev.ready || !next.ready || (prev.spaces.size && !next.spaces.size)) return [];
  const out = [];
  const goneTabs = new Set();
  // a pane that moved to another tab is still open
  const moved = new Set([...next.tabs.values()].flatMap((t) => t.panes.map((p) => p.terminal)));
  for (const [id, s] of prev.spaces) {
    if (next.spaces.has(id)) continue;
    const tabs = s.tabs.map((t) => prev.tabs.get(t)).filter((t) => t?.panes.length);
    s.tabs.forEach((t) => goneTabs.add(t));
    if (tabs.length) out.push({ kind: "space", name: s.named ? s.name : null, folder: s.folder, machine: s.machine, tabs: tabs.map(pick) });
  }
  for (const [id, t] of prev.tabs) {
    if (goneTabs.has(id)) continue;
    const now = next.tabs.get(id);
    if (!now) {
      if (t.panes.length) out.push({ kind: "tab", space: t.space, ...pick(t) });
      continue;
    }
    for (const p of t.panes) if (!next.paneIds.has(p.pane)) out.push({ kind: "pane", tab: id, space: t.space, ...pick({ ...t, panes: [p] }) });
  }
  return withoutTerminals(out, moved);
}

// floating takes a pane away without closing it, so it is not something to reopen
export function withoutTerminals(entries, parked) {
  const keep = (t) => ({ ...t, panes: t.panes.filter((p) => !parked.has(p.terminal)) });
  return (entries ?? [])
    .map((e) => (e.kind === "space" ? { ...e, tabs: e.tabs.map(keep).filter((t) => t.panes.length) } : keep(e)))
    .filter((e) => (e.kind === "space" ? e.tabs.length : e.panes.length));
}

export function remember(list, entries, now = Date.now()) {
  const stamped = entries.map((e) => ({ ...e, at: now }));
  return [...(list ?? []), ...stamped].slice(-MAX_UNDO);
}

const open = (p) => clean({ folder: p.cwd, argv: p.shell ? undefined : p.argv ?? undefined });

function tabSteps(t, space) {
  const [first, ...rest] = t.panes;
  const steps = [["tab.new", clean({ space, name: t.name, ...open(first) })]];
  for (const p of rest) steps.push(["terminal.open", { ...open(p), place: "right" }]);
  return steps;
}

// current: { spaces: Set of ids, tabs: Set of ids, live: Set of terminal addresses }
export function reopenSteps(entry, current) {
  if (!entry) return [];
  const kept = (p) => p.terminal && current.live?.has(p.terminal);
  if (entry.kind === "pane" && current.tabs.has(entry.tab)) {
    const [p] = entry.panes;
    if (kept(p)) return [["tab.select", { id: entry.tab }], ["terminal.keep", { terminal: p.terminal, place: "right" }]];
    return [["tab.select", { id: entry.tab }], ["terminal.open", { ...open(p), place: "right" }]];
  }
  if (entry.kind === "pane" || entry.kind === "tab") {
    const space = current.spaces.has(entry.space) ? entry.space : undefined;
    const [first] = entry.panes;
    if (entry.panes.length === 1 && kept(first)) return [["terminal.keep", { terminal: first.terminal, place: "tab" }]];
    return tabSteps(entry, space);
  }
  if (entry.kind === "space") {
    const [first, ...tabs] = entry.tabs;
    const steps = [["space.new", clean({ name: entry.name, folder: entry.folder, machine: entry.machine ?? undefined, tab: first.name, ...open(first.panes[0]) })]];
    for (const p of first.panes.slice(1)) steps.push(["terminal.open", { ...open(p), place: "right" }]);
    for (const t of tabs) steps.push(...tabSteps(t, undefined));
    return steps;
  }
  return [];
}

export function describe(entry) {
  const dir = (p) => (p?.cwd ? folderName(p.cwd) || "/" : "terminal");
  if (entry.kind === "space") return entry.name ?? dir(entry.tabs[0]?.panes[0]);
  return entry.name ?? dir(entry.panes[0]);
}
