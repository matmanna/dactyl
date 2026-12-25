// claude code's permission prompt in a pane, and a person's answer to it. compat/rex-cli/agentprompts.py reads the same screens
import { terminals, terminalRows, run } from "herdr";

const TITLES = ["Bash command", "Create file", "Edit file"];
const FOOT = "tab to amend \u00b7 esc to cancel";
const OPTION = /^ [\u276f ] (\d)\. (.+)$/;
// more than this goes to the pane, where all of it can be read
const LINES = 12;
const LONGEST = 600;
// a prompt that took another's place a moment ago is not the one the person read
const SETTLED = 800;
const RETRY = 300;
const TRIES = 20;
const SAID = 6000;

export function parse(screen) {
  const lines = screen.map((line) => line.trimEnd());
  while (lines.length && !lines.at(-1)) lines.pop();
  if (lines.pop()?.trim() !== FOOT) return null;
  const first = lines.findLastIndex((line) => OPTION.exec(line)?.[1] === "1");
  const top = lines.slice(0, Math.max(0, first)).findLastIndex((line) => /^\u2500{20,}$/.test(line));
  if (top < 0) return null;
  const options = [];
  for (const line of lines.slice(first).filter(Boolean)) {
    const found = OPTION.exec(line);
    if (found && Number(found[1]) === options.length + 1) options.push(found[2]);
    else if (!line.startsWith("      ")) return null;
  }
  const asked = lines.slice(top + 1, first).filter(Boolean);
  const dashes = asked.filter((line) => /^\u254c+$/.test(line));
  if (options[0] !== "Yes" || options.at(-1) !== "No" || options.filter((o) => o === "No").length !== 1) return null;
  if (dashes.length !== 2 || dashes.some((d) => d.length !== lines[top].length)) return null;
  if (!TITLES.includes(asked[0].trim()) || !asked.at(-1).startsWith(" Do you want to ")) return null;
  if (asked.some((line) => line.includes("cannot be shown in full") || /[\p{C}\p{Zl}\p{Zp}]/u.test(line))) return null;
  return { lines: asked.filter((line) => !dashes.includes(line)).map((line) => line.slice(1)), yes: "1", no: String(options.length) };
}

function screenOf(t) {
  const total = terminalRows(t.address, 0, 1)?.total;
  const count = Math.min(t.rows ?? 0, 128, total ?? 0);
  if (!count) return null;
  return terminalRows(t.address, total - count, count)?.rows.map((row) => row.cells.map((c) => c.text || " ").join("")) ?? null;
}

// { key, lines, yes, no } of the prompt this terminal shows now, or null when it can only be answered in its pane
export function promptOf(address) {
  const t = !String(address ?? "/").includes("/") && terminals().find((x) => x.address === address);
  const said = t?.report;
  if (said?.state !== "blocked" || said.kind !== "permission" || said.app !== "claude-code") return null;
  const screen = screenOf(t);
  const found = screen && parse(screen);
  if (!found || found.lines.length > LINES || found.lines.join("").length > LONGEST) return null;
  return { ...found, key: JSON.stringify([address, t.status_ms, t.turn, said.msg, found.lines]) };
}

// what each card shows, since when
const shown = new Map();
// when an answer was last refused
const refused = new Map();

// the prompt to draw in a card. the report can come before the dialog is drawn, so it looks again a few times
export function promptIn(address, cx) {
  const p = promptOf(address);
  const was = shown.get(address);
  if (p) {
    if (was?.key !== p.key) shown.set(address, { key: p.key, at: Date.now() });
    return p;
  }
  const tries = was?.tries ?? 0;
  if (tries < TRIES && !was?.waiting && cx?.timer) {
    shown.set(address, { tries: tries + 1, waiting: true });
    cx.timer.after(RETRY, (cx2) => {
      const now = shown.get(address);
      if (now) now.waiting = false;
      cx2.notify();
    });
  }
  return null;
}

export function forgetPrompt(address) {
  shown.delete(address);
  refused.delete(address);
}

export const wasRefused = (address) => Date.now() - (refused.get(address) ?? -Infinity) < SAID;

// presses the key only while the prompt that was read is still the one on the screen
export function answer(address, read, yes, cx) {
  const now = promptOf(address);
  if (now?.key !== read.key || Date.now() - (shown.get(address)?.at ?? Infinity) < SETTLED) {
    refused.set(address, Date.now());
    cx?.timer?.after(SAID + 50, (cx2) => cx2.notify());
    return false;
  }
  refused.delete(address);
  run("terminal.send_key", { keys: yes ? now.yes : now.no, terminal: address });
  return true;
}
