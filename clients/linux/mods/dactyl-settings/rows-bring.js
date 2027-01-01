// copying from a Herdr, Rex or Ghostty setup, one row for each that has something Dactyl does not have yet
import { notify, checking } from "herdr";
import { findSetups, bringOver, choicesOf, troubles, amountOf, copyState, stopCopy, takeBack, settled } from "./dactyl-bring.js";
import { tookBack, sessions, stayed } from "./dactyl-took-back.js";

export async function loadBringRows(screen, cx) {
  if (checking()) return;
  [screen.setups, screen.copied] = await Promise.all([findSetups(), copyState()]);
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

// a question in the list. Cancel is the one Enter takes, and yes does not count for a press that follows the asking
function question(screen, cx, { id, title, message, yes }, act) {
  const sure = settled();
  screen.openPick(cx, {
    id, title, message, options: [{ value: "no", label: "Cancel" }, { value: "yes", label: yes }],
    set: (cx, v) => { if (v === "yes" && sure()) act(cx); },
  });
}

// many shells at once are asked about first
function ask(screen, cx, source, choice) {
  if (!(choice.terminals > (screen.setups?.large ?? Infinity))) return bring(screen, cx, source, choice);
  question(screen, cx, {
    id: `bring-sure-${source.id}`, title: `Copy ${choice.sessions} sessions?`, message: `This opens ${choice.terminals} terminals, and each starts a shell`,
    yes: `Copy ${amountOf(choice.sessions, choice.terminals)}`,
  }, (cx) => bring(screen, cx, source, choice));
}

async function say(screen, cx, verb, said) {
  const { title, body, failed } = tookBack(verb, said);
  notify({ title, body, level: failed ? "error" : "success" });
  await screen.load(cx);
  await loadBringRows(screen, cx);
}

function restore(screen, cx) {
  cx.spawn(async (cx) => {
    await screen.writing;
    await say(screen, cx, "restore", await takeBack("restore"));
  });
}

function remove(screen, cx) {
  cx.spawn(async (cx) => {
    const said = await takeBack("remove", "--dry-run");
    if (said.state === "failed" || !said.removed) return say(screen, cx, "remove", said);
    question(screen, cx, {
      id: "bring-remove-sure", title: `Remove ${sessions(said.removed)}?`, message: ["Their history goes", stayed(said)].filter(Boolean).join(". "),
      yes: `Remove ${sessions(said.removed)}`,
    }, (cx) => cx.spawn(async (cx) => say(screen, cx, "remove", await takeBack("remove"))));
    cx.notify();
  });
}

function lastRow(screen, add) {
  const copy = screen.copied;
  if (!copy?.running && !copy?.copied && !copy?.changed) return;
  const back = { label: "Restore theme and settings", press: (cx) => restore(screen, cx) };
  const main = copy.running ? { label: "Stop", press: () => stopCopy(copy.run) }
    : copy.copied ? { label: "Remove copied sessions", press: (cx) => remove(screen, cx) } : back;
  add("about", "bring-last", "Copies", { type: "button", ...main }, {
    note: copy.running ? "Copying now" : copy.copied ? `${sessions(copy.copied)} copied` : "Theme or settings changed",
    aside: !copy.running && copy.copied && copy.changed ? back : undefined,
    words: "undo remove restore copied sessions import theme settings stop last copy",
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
