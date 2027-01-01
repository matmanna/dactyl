// a still picture of terminals: where a tab's panes are and what they show, in color
import { panes, terminals } from "herdr";
import { dactyl, lastLine } from "./dactyl-command.js";

const NAMED = { 30: 0, 40: 0, 90: 8, 100: 8 };
const CODE = /(\x1b\[[0-9;:]*m)|\x1b\[[0-9;:?<=>]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][0-9A-Z]|[\x00-\x08\x0b-\x1f]/;
const two = (n) => Math.min(255, Number(n) || 0).toString(16).padStart(2, "0");

// 0 to 15 are the theme's own
function indexed(n) {
  if (n < 16) return n;
  if (n > 231) return `#${two(8 + (n - 232) * 10).repeat(3)}`;
  return `#${[36, 6, 1].map((by) => Math.floor((n - 16) / by) % 6).map((v) => two(v && 55 + v * 40)).join("")}`;
}

function restyle(style, list) {
  // 38:2::r:g:b and 4:3 are one part, 38;2;r;g;b is five
  const parts = list.split(";");
  for (let i = 0; i < parts.length; i++) {
    const own = parts[i].split(":");
    const n = Number(own[0]) || 0;
    if (n === 38 || n === 48) {
      const more = own.length > 1 ? own.slice(1) : parts.slice(i + 1);
      const mode = Number(more[0]);
      const rgb = own.length > 1 ? own.slice(-3) : more.slice(1, 4);
      style[n === 38 ? "fg" : "bg"] = mode === 5 ? indexed(Number(more[1]) || 0) : `#${rgb.map(two).join("")}`;
      if (own.length < 2) i += mode === 5 ? 2 : 4;
    } else if (n === 0) Object.assign(style, { fg: null, bg: null, bold: false, turned: false });
    else if (n === 1 || n === 22) style.bold = n === 1;
    else if (n === 7 || n === 27) style.turned = n === 7;
    else if (n === 39) style.fg = null;
    else if (n === 49) style.bg = null;
    else for (const from of [30, 40, 90, 100]) if (n >= from && n < from + 8) style[from % 60 === 30 ? "fg" : "bg"] = NAMED[from] + n - from;
  }
}

// rows of runs: [text, color, background, bold]. a color is 0 to 15, #rrggbb or null for the terminal's own.
// with turned colors, "bg" and "fg" name those own colors
export function runsOf(text) {
  const style = { fg: null, bg: null, bold: false, turned: false };
  return text.replace(/\r/g, "").split("\n").map((line) => {
    const row = [];
    let rest = line;
    while (rest) {
      const hit = CODE.exec(rest);
      const said = hit ? rest.slice(0, hit.index) : rest;
      if (said) {
        const [fg, bg] = style.turned ? [style.bg ?? "bg", style.fg ?? "fg"] : [style.fg, style.bg];
        const last = row.at(-1);
        if (last && last[1] === fg && last[2] === bg && last[3] === style.bold) last[0] += said;
        else row.push([said, fg, bg, style.bold]);
      }
      if (!hit) break;
      if (hit[1]) restyle(style, hit[1].slice(2, -1));
      rest = rest.slice(hit.index + hit[0].length);
    }
    return row;
  });
}

// the rows in view. a long history has thousands more, so sh cuts them off
async function screenOf(p) {
  const { offset, len } = p.scroll ?? {};
  const rows = terminals().find((x) => x.address === p.terminal)?.rows || 60;
  const cut = p.scroll ? `sed -n '${offset + 1},${offset + len}p;${offset + len}q'` : `tail -n ${rows}`;
  const r = await dactyl(["block", "capture", "--block", `block:${p.terminal}`, "--format", "vt"], { timeout: 5000 },
    (command, args) => ["sh", ["-c", `all=$("$@") || exit $?; printf '%s\\n' "$all" | ${cut}`, "sh", command, ...args]]);
  if (r.code !== 0) throw new Error(lastLine(r));
  return runsOf(r.stdout);
}

const own = (tab) => panes().filter((p) => p.tab === tab);
export const seenIn = (tab) => own(tab).map((p) => p.terminal).join();

// the tree of a tab's panes as `window inspect` gives it
export async function treeOf(tab) {
  const list = own(tab);
  if (list.length === 1) return { rect: [0, 0, 1, 1], block_id: `block:${list[0].terminal}` };
  const machine = list[0]?.terminal?.split("/").slice(0, -1).join("/");
  const r = await dactyl([...(machine ? ["-S", machine] : []), "window", "inspect", `window:${tab}`, "--json"], { timeout: 5000 });
  if (r.code !== 0) throw new Error(lastLine(r));
  return JSON.parse(r.stdout).layers[0].layout;
}

// the tab in view, and the one in hand. null when a pane of theirs is not a terminal
export async function pictureOf(shown, tab) {
  const seen = seenIn(shown);
  const list = [...own(shown), ...(tab ? own(tab) : [])];
  if (!list.length || list.some((p) => !p.terminal)) return null;
  const text = {};
  const [under, hand] = await Promise.all([treeOf(shown), tab ? treeOf(tab) : null, ...list.map(async (p) => { text[p.terminal] = await screenOf(p); })]);
  return { seen, under, hand, text };
}
