// copying from a Herdr, Rex or Ghostty setup, one row for each that has something Dactyl does not have yet
import { notify, checking } from "herdr";
import { findSetups, bringOver, choicesOf, troubles, amountOf, lastCopy, stopCopy, takeBack } from "./dactyl-bring.js";
import { tookBack } from "./dactyl-took-back.js";

export async function loadBringRows(screen, cx) {
  if (checking()) return;
  [screen.setups, screen.copied] = await Promise.all([findSetups(), lastCopy()]);
  cx.notify();
}

function bring(screen, cx, source, choice) {
  if (screen.bringing) return;
  screen.bringing = source.id;
  cx.notify();
  cx.spawn(async (cx) => {
    // a setting changed a moment ago is written first
    await screen.writing;
    const lines = await bringOver(choice.ids);
    const wrong = troubles(lines);
    notify(wrong.length ? { title: "Not everything was copied", body: wrong.join("\n"), level: "error" }
      : lines.some((l) => l.state === "stopped") ? { title: "Copy stopped", level: "info" }
      : { title: `Copied from ${source.name}`, body: choice.label, level: "success" });
    await screen.load(cx);
    screen.bringing = null;
    await loadBringRows(screen, cx);
  });
}

// many shells at once are asked about first. Cancel is the one Enter takes
function ask(screen, cx, source, choice) {
  if (!(choice.terminals > (screen.setups?.large ?? Infinity))) return bring(screen, cx, source, choice);
  screen.openPick(cx, {
    id: `bring-sure-${source.id}`, title: `Copy ${choice.sessions} sessions?`, message: `This opens ${choice.terminals} terminals, and each starts a shell`,
    options: [{ value: "no", label: "Cancel" }, { value: "yes", label: `Copy ${amountOf(choice.sessions, choice.terminals)}` }],
    set: (cx, v) => { if (v === "yes") bring(screen, cx, source, choice); },
  });
}

function undo(screen, cx, verb) {
  cx.spawn(async (cx) => {
    await screen.writing;
    const said = tookBack(verb, await takeBack(verb));
    notify({ title: said.title, body: said.body, level: said.failed ? "error" : "success" });
    await screen.load(cx);
    await loadBringRows(screen, cx);
  });
}

function lastRow(screen, add) {
  const copy = screen.copied;
  const made = copy?.sessions?.length ?? 0;
  const changed = Object.keys(copy?.files ?? {}).length > 0;
  if (!made && !changed && !copy?.running) return;
  const restore = { label: "Restore theme and settings", press: (cx) => undo(screen, cx, "restore") };
  const main = copy.running ? { label: "Stop", press: () => stopCopy(copy.run) }
    : made ? { label: "Remove copied sessions", press: (cx) => undo(screen, cx, "remove") } : restore;
  add("about", "bring-last", "Last copy", { type: "button", ...main }, {
    note: made ? `${made} session${made === 1 ? "" : "s"} copied` : "Theme or settings changed",
    aside: changed && made && !copy.running ? restore : undefined,
    words: "undo remove restore copied sessions import theme settings stop",
  });
}

export function bringRows(screen, add) {
  lastRow(screen, add);
  for (const source of screen.setups?.sources ?? []) {
    let choices = choicesOf(source);
    if (!choices.length) continue;
    // in a window that is being used, sessions are not what Enter lands on
    if (screen.setups.in_use) choices = [...choices].sort((a, b) => (a.kind === "sessions") - (b.kind === "sessions"));
    const has = (kind) => choices.some((c) => c.kind === kind);
    const notes = [has("live") && "A running session closed here also ends in Rex", has("plugins") && "Plugins run with your full access"].filter(Boolean);
    add("about", `bring-${source.id}`, `Copy from ${source.name}`, {
      type: "pick", shown: screen.bringing === source.id ? "Copying..." : "Choose", value: undefined,
      message: notes.join(". ") || undefined,
      options: choices.map((c) => ({ value: c.kind, label: c.label })),
      set: (cx, kind) => ask(screen, cx, source, choices.find((c) => c.kind === kind)),
    }, { note: choices.map((c) => c.label).join("\n"), words: "migrate import bring over move switch herdr rex ghostty sessions theme font shortcuts machines plugins" });
  }
}
