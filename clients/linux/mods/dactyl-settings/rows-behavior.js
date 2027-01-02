// rows for how panes, tabs and closing behave: all layout options
const ROWS = [
  ["layout", "bar_hidden", "toolbar top show reveal minimize maximize close buttons", ({ buttons }) => (buttons ? "The window's minimize, maximize and close buttons go with it" : undefined)],
  ["layout", "pane_headers", "title bar header buttons"],
  ["layout", "activity_view", "agent status waiting eye below replace sidebar"],
  ["layout", "tab_numbers", "position shortcut ctrl"],
  ["layout", "tab_icons", "program logo tabs"],
  ["layout", "tabs_fill", "width stretch tabs bar"],
  ["appearance", "pane_fade", "dim inactive unfocused focus split"],
  ["appearance", "pane_outline", "border highlight active focused split"],
  ["closing", "ask_close", "confirm quit running warn x button"],
  ["closing", "ask_window", "confirm quit exit running warn", "Your window manager's close key never asks"],
];

export function behaviorRows(add, specs, active, set, win = {}) {
  for (const [section, id, words, note] of ROWS) {
    const spec = specs[id];
    if (!spec) continue;
    const control = spec.kind === "switch"
      ? { type: "switch", value: Boolean(active[id]) }
      : { type: "seg", value: active[id], options: spec.choices };
    add(section, id, spec.label, { ...control, set: (cx, v) => set(cx, id, v) }, { words, note: typeof note === "function" ? note(win) : note });
  }
}
