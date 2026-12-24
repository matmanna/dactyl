export const FLOATS = "dactyl.floats";

export const floatKey = (terminal) => `float-${terminal}`;

export function add(list, terminal) {
  const rest = (list ?? []).filter((f) => f.terminal !== terminal);
  return [...rest, { terminal, key: floatKey(terminal), minimized: false, overlay: null }];
}

export const drop = (list, terminal) => (list ?? []).filter((f) => f.terminal !== terminal);

export function patch(list, terminal, change) {
  return (list ?? []).map((f) => (f.terminal === terminal ? { ...f, ...change } : f));
}

// which windows to hide or bring back: any shown window hides them all, otherwise all return
export function allPlan(list) {
  const shown = (list ?? []).filter((f) => !f.minimized);
  return shown.length ? { minimize: shown.map((f) => f.terminal), restore: [] } : { minimize: [], restore: (list ?? []).map((f) => f.terminal) };
}

// the focused floating window hides; with none focused the last hidden one returns
export function onePlan(list, focusedTerminal) {
  const f = (list ?? []).find((x) => x.terminal === focusedTerminal && !x.minimized);
  if (f) return { minimize: [f.terminal], restore: [] };
  const hidden = [...(list ?? [])].reverse().find((x) => x.minimized);
  return { minimize: [], restore: hidden ? [hidden.terminal] : [] };
}

// docking needs a space: floating the last pane leaves none, and terminal.keep then has nowhere to go
export function keepSteps(terminal, spaceCount) {
  const keep = (place) => ["terminal.keep", { terminal, place }];
  return spaceCount ? [keep("right")] : [["space.new", {}], keep("tab")];
}

export function layoutFor(terminal, bar = "dactyl-float") {
  return {
    type: "column",
    children: [
      { type: "block", size: { px: 30 }, content: { mod: bar, props: { terminal } } },
      { type: "block", content: { terminal } },
    ],
  };
}
