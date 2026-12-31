// copying from a Herdr, Rex or Ghostty setup, one row for each that has something Dactyl does not have yet
import { notify, checking } from "herdr";
import { findSetups, bringOver, choicesOf, troubles } from "./dactyl-bring.js";

export async function loadBringRows(screen, cx) {
  if (checking()) return;
  screen.setups = await findSetups();
  cx.notify();
}

function bring(screen, cx, source, choice) {
  if (screen.bringing) return;
  screen.bringing = source.id;
  cx.notify();
  cx.spawn(async (cx) => {
    // a setting changed a moment ago is written first
    await screen.writing;
    const wrong = troubles(await bringOver(choice.ids));
    notify(wrong.length ? { title: "Not everything was copied", body: wrong.join("\n"), level: "error" }
      : { title: `Copied from ${source.name}`, body: choice.label, level: "success" });
    await screen.load(cx);
    screen.bringing = null;
    await loadBringRows(screen, cx);
  });
}

export function bringRows(screen, add) {
  for (const source of screen.setups?.sources ?? []) {
    const choices = choicesOf(source);
    if (!choices.length) continue;
    const has = (kind) => choices.some((c) => c.kind === kind);
    const notes = [has("live") && "A running session that you close in Dactyl also ends in Rex", has("plugins") && "Plugins run with your full access"].filter(Boolean);
    add("about", `bring-${source.id}`, `Copy from ${source.name}`, {
      type: "pick", shown: screen.bringing === source.id ? "Copying..." : "Choose", value: undefined,
      message: notes.join(". ") || undefined,
      options: choices.map((c) => ({ value: c.kind, label: c.label })),
      set: (cx, kind) => bring(screen, cx, source, choices.find((c) => c.kind === kind)),
    }, { note: choices.map((c) => c.label).join("\n"), words: "migrate import bring over move switch herdr rex ghostty sessions theme font shortcuts machines plugins" });
  }
}
