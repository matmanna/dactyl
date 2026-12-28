// what claude code asks in a pane, and a person's answer to it. compat/rex-cli/agentprompts.py reads the same screens
import { agents, terminals, terminalRows, run } from "herdr";

const TITLES = ["Bash command", "Create file", "Edit file"];
const FOOT = "tab to amend \u00b7 esc to cancel";
const OPTION = /^ [\u276f ] (\d)\. (.+)$/;
const QUESTION_FOOT = /^\u2191\/\u2193 to navigate \u00b7 (?:\u2190\/\u2192 to switch \u00b7 )?enter to select \u00b7 esc to cancel$/;
const CHOICE = /^  [\u276f ] (\d)\. (.+)$/;
const PLAN_FOOT = /^ctrl\+g to edit in .+ \u00b7 esc to cancel$/;
const PLAN_CHOICE = /^   [\u276f ] (\d)\. (.+)$/;
const OWN = "Type something else";
const PLAN_OWN = "Tell Claude what to change";
const HIDDEN = /[\p{C}\p{Zl}\p{Zp}]/u;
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
  const options = choices(lines.slice(first), OPTION, 6);
  if (!options) return null;
  const asked = lines.slice(top + 1, first).filter(Boolean);
  const dashes = asked.filter((line) => /^\u254c+$/.test(line));
  const labels = options.map((o) => o.label);
  if (labels[0] !== "Yes" || labels.at(-1) !== "No" || labels.filter((o) => o === "No").length !== 1) return null;
  if (dashes.length !== 2 || dashes.some((d) => d.length !== lines[top].length)) return null;
  if (!TITLES.includes(asked[0].trim()) || !asked.at(-1).startsWith(" Do you want to ")) return null;
  if (asked.some((line) => line.includes("cannot be shown in full")) || lines.slice(top + 1).some((line) => HIDDEN.test(line))) return null;
  return {
    lines: asked.filter((line) => !dashes.includes(line)).map((line) => line.slice(1)), yes: "1", no: String(options.length),
    options: options.map((o) => ({ label: [o.label, ...o.more].join(" "), more: "" })),
  };
}

// numbered options from 1 up, each with the lines under it, or null when anything else is among them
function choices(lines, pattern, indent) {
  const options = [];
  for (const line of lines.filter(Boolean)) {
    const found = pattern.exec(line);
    if (found && Number(found[1]) === options.length + 1) options.push({ label: found[2], more: [] });
    else if (options.length && line.startsWith(" ".repeat(indent))) options.at(-1).more.push(line.trim());
    else return null;
  }
  return options;
}

// a question or a plan: { lines, options, own }, where own is the option that takes text, if there is one
export function parseQuestion(screen) {
  const lines = screen.map((line) => line.trimEnd());
  while (lines.length && !lines.at(-1)) lines.pop();
  const foot = lines.pop()?.trim() ?? "";
  const plan = PLAN_FOOT.test(foot);
  if (!plan && !QUESTION_FOOT.test(foot)) return null;
  const pattern = plan ? PLAN_CHOICE : CHOICE;
  const first = lines.findLastIndex((line) => pattern.exec(line)?.[1] === "1");
  const top = lines.slice(0, Math.max(0, first)).findLastIndex((line) => (plan ? /^\u2594{20,}$/ : /^\u2500{20,}$/).test(line));
  if (top < 0 || !(plan ? /^   Ready to code\?$/ : /^  Ask(?: \u00b7|  )/).test(lines[top + 1])) return null;
  const options = choices(lines.slice(first), pattern, plan ? 8 : 7);
  const asked = lines.slice(top + 2, first).filter((line) => line && !(plan && /^  [\u2500\u254c]+$/.test(line)));
  if (!options || options.length < 2 || !asked.length || options.some((o) => o.label.startsWith("["))) return null;
  if (lines.slice(top + 1).some((line) => HIDDEN.test(line))) return null;
  if (plan) {
    // a plan that does not fit is cut at an arrow, and the rule at that end is missing
    const shown = lines.slice(top + 2, first).filter(Boolean);
    const end = shown.findIndex((line) => /^  \u2500+$/.test(line));
    const edge = (i) => /^  \u254c+$/.test(shown[i] ?? "");
    if (end < 4 || !edge(1) || !edge(end - 1) || shown.slice(0, end).some((line) => /[\u2191\u2193]$/.test(line))) return null;
  }
  // the cursor on that option means someone writes in the pane
  if (plan && lines.slice(first).findLast((line) => pattern.test(line)).includes("\u276f")) return null;
  const own = options.at(-1).label === (plan ? PLAN_OWN : OWN) ? String(options.length) : null;
  return {
    lines: asked.map((line) => line.slice(plan ? 3 : 2)),
    options: options.map((o, i) => ({ label: o.label, more: String(i + 1) === own ? "" : o.more.join(" ") })),
    own,
  };
}

function crc32(text) {
  let crc = ~0;
  for (const hex of encodeURIComponent(text.toWellFormed?.() ?? text).match(/%..|./gs) ?? []) {
    crc ^= hex.length > 1 ? parseInt(hex.slice(1), 16) : hex.charCodeAt(0);
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  return (~crc >>> 0).toString(16).padStart(8, "0");
}

// names one state of one terminal, as tag() in agentprompts.py does
export const tag = (since, ...parts) => `${since}-${crc32(parts.join("\n"))}`;

function screenOf(t) {
  const total = terminalRows(t.address, 0, 1)?.total;
  const count = Math.min(t.rows ?? 0, 128, total ?? 0);
  if (!count) return null;
  return terminalRows(t.address, total - count, count)?.rows.map((row) => row.cells.map((c) => c.text || " ").join("")) ?? null;
}

const terminalOf = (address) => !String(address ?? "/").includes("/") && terminals().find((x) => x.address === address);
// status_ms in terminals() stays as it was when the window met the terminal
const since = (address) => agents().find((a) => a.address === address)?.since;

// { key, lines, options, yes, no, own, id } of what this terminal asks now, or null when it can only be answered in its pane
export function promptOf(address) {
  const t = terminalOf(address);
  const said = t?.report;
  if (said?.state !== "blocked" || said.app !== "claude-code") return null;
  const screen = ["permission", "question"].includes(said.kind) && screenOf(t);
  const found = screen && ((said.kind === "permission" && parse(screen)) || parseQuestion(screen));
  if (!found) return null;
  return {
    ...found, key: JSON.stringify([address, since(address), t.turn, said.msg, found.lines, found.options]),
    id: tag(since(address), found.lines.join("\n"), ...found.options.map((o) => o.label)),
  };
}

// names what a reply to this terminal answers, or null when it takes none
export function replyTo(address) {
  const t = terminalOf(address);
  if (["done", "idle", "error"].includes(t?.report?.state)) return tag(since(address), "");
  const p = promptOf(address);
  return p?.own ? p.id : null;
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
export function answer(address, read, key, cx) {
  const now = promptOf(address);
  const drawn = shown.get(address);
  if (now?.key !== read.key || drawn?.key !== read.key || Date.now() - drawn.at < SETTLED) {
    refused.set(address, Date.now());
    cx?.timer?.after(SAID + 50, (cx2) => cx2.notify());
    return false;
  }
  refused.delete(address);
  run("terminal.send_key", { keys: key, terminal: address });
  return true;
}
