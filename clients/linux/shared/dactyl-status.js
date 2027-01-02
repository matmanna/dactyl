import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { exec, checking, settings, layoutOptions, shared, setShared, notify } from "herdr";
import { drawnTerminals } from "./dactyl-once.js";
import { repeat } from "./dactyl-repeat.js";
import { resting, during, duringSlow, STEPS } from "./dactyl-motion.js";

let cache = { at: 0, map: new Map() };

// address -> what the program last reported: { state, kind, msg, progress, app, title }
function reports() {
  const now = Date.now();
  if (now - cache.at > 150) {
    const map = new Map();
    for (const t of drawnTerminals()) if (t.report && typeof t.report === "object") map.set(t.address, t.report);
    cache = { at: now, map };
  }
  return cache.map;
}

export function reportOf(address) {
  return (address && reports().get(address)) || null;
}

const RANK = { blocked: 0, failed: 1, done: 2, working: 3, idle: 4 };

const CONSOLE = "Console: ";

// omp says it is blocked while a command in its bash tool's terminal seems to wait for keys.
// the start of msg is the only sign that this is not a question
export function consoleOf(report) {
  if (report?.state !== "blocked" || report.app !== "omp" || report.kind !== "question" || !report.msg?.startsWith(CONSOLE)) return null;
  return report.msg.slice(CONSOLE.length).split("\n", 1)[0].trim();
}

const AGENTS = ["omp", "pi", "claude", "codex", "opencode", "crush", "gemini", "bob"];
// run like this an agent asks the person something itself
const ADMIN = ["auth", "config", "install", "login", "logout", "mcp", "plugin", "setup", "uninstall", "update"];

// an agent at work in that terminal reads keys the whole time, so its wait says nothing
export function runsAgent(report) {
  const command = consoleOf(report)?.replace(/^cd\s+("[^"]*"|'[^']*'|[^\s;&|]+)\s*&&\s*/, "");
  // with a second command in the line, that one may be what waits
  if (!command || /[;&|]/.test(command.replace(/"(\\.|[^"\\])*"|'[^']*'/g, ""))) return false;
  const words = command.split(/\s+/);
  while (/^\w+=/.test(words[0] ?? "")) words.shift();
  return AGENTS.includes(words[0]?.split("/").pop()) && !ADMIN.includes(words[1]);
}

// a wait for input is a guess that omp takes back by itself, so it is told about only once it has lasted
export const LASTS = 10000;
const HELD = "dactyl.notices.console";

const held = () => (Array.isArray(shared(HELD)) ? shared(HELD) : []);

// true while the notice about this terminal is not due. releaseHeld posts it again when it is
export function holdNotice(notice, now = Date.now()) {
  const address = notice.action?.args?.terminal;
  const report = reportOf(address);
  if (consoleOf(report) === null) return false;
  if (runsAgent(report)) return true;
  const was = held().find((h) => h.address === address && h.msg === report.msg);
  if (was && now - was.at >= LASTS) return false;
  if (!was) {
    const { title, body, level, icon, action } = notice;
    setShared(HELD, [...held().filter((h) => h.address !== address), { address, msg: report.msg, at: now, notice: { title, body, level, icon, action } }]);
  }
  return true;
}

export function releaseHeld(now = Date.now()) {
  const list = held();
  if (!list.length) return;
  const still = list.filter((h) => reportOf(h.address)?.msg === h.msg && consoleOf(reportOf(h.address)) !== null);
  const due = still.filter((h) => !h.posted && now - h.at >= LASTS);
  if (still.length === list.length && !due.length) return;
  setShared(HELD, still.map((h) => (due.includes(h) ? { ...h, posted: true } : h)));
  for (const { notice } of due) notify({ title: notice.title ?? "Dactyl", body: notice.body ?? "", level: notice.level ?? "info", ...(notice.icon && { icon: notice.icon }), action: notice.action });
}

// also while the window is minimized, which is when a notice goes to the desktop
export function watchHeld(cx) {
  if (!checking()) repeat(cx, 1000, () => releaseHeld(), () => false);
}

// herdr's status plus the report's own word, so a reported error shows as failed
export function stateOf(status, report) {
  if (report?.state === "error") return "failed";
  if (status === "blocked" && runsAgent(report)) return "working";
  return status ?? null;
}

export function mostUrgent(list) {
  return [...list].sort((a, b) => (RANK[a.state] ?? 9) - (RANK[b.state] ?? 9))[0] ?? null;
}

const KIND = { permission: "Needs permission", question: "Has a question", auth: "Needs sign-in" };

// one line saying what the agent wants or is doing, or "" when it said nothing
export function lineOf(state, report) {
  const msg = (report?.msg ?? "").split("\n", 1)[0].trim();
  const command = consoleOf(report);
  if (command !== null) {
    if (state === "blocked") return `Command waits for input: ${command}`;
    if (state === "working") return `In a console: ${command}`;
  }
  if (state === "blocked") {
    const kind = KIND[report?.kind] ?? "Needs input";
    return msg ? `${kind}: ${msg}` : kind;
  }
  if (state === "failed") return msg ? `Failed: ${msg}` : "Failed";
  if (state === "working") return msg;
  return "";
}

// one swing of a dot, from dim to bright and back; the middle dot is half a swing behind the outer two
const SWING = [0.3, 0.47, 0.83, 1, 0.83, 0.47];

export function workingDots(t, gap = 3) {
  const still = resting();
  const dot = (behind) => {
    const at = (step) => SWING[(step + behind) % STEPS];
    if (still) return div().size(4).rounded(2).flex_none().bg(t.muted).opacity(at(STEPS / 2));
    return div().relative().size(4).flex_none().children([...new Set(SWING)].map((level) =>
      during(4, (step) => at(step) === level).absolute().left(0).top(0).rounded(2).bg(t.muted).opacity(level)));
  };
  return h_flex().flex_none().gap(gap).items_center().children([dot(0), dot(STEPS / 2), dot(0)]);
}

// the mark at the end of a row: dots while working; other states show as a dot in the deck's cutout
export function indicator(state, t) {
  return state === "working" ? workingDots(t) : null;
}

// rows without a deck (group headers, the session switcher) carry the state as a dot
export function rowMark(state, t, size = 6) {
  if (state === "working") return workingDots(t);
  const { attentionColor: color } = deckMark(state, t);
  return color ? div().size(size).rounded(size / 2).flex_none().bg(color) : null;
}

// the dot in a deck's cutout: accent when finished and unseen, the needs colour when waiting, red when failed
export function deckMark(state, t) {
  const color = state === "done" ? (t.finished ?? t.select ?? t.accent) : state === "blocked" ? (t.needs ?? t.blocked) : state === "failed" ? t.failed : null;
  return { attention: Boolean(color), attentionColor: color ?? undefined };
}

// an icon with a state dot in a cutout at its top right corner
export function badged(icon, color, ring) {
  return div().relative().size(16).flex_none().child(icon)
    .when(Boolean(color), (e) => e.child(
      div().absolute().left(8).top(-3).size(11).rounded(6).bg(ring).flex().items_center().justify_center()
        .child(div().size(7).rounded(4).flex_none().bg(color))));
}

// agents of one tab or session, each as { state, report, agent }
export function agentStates(agentList) {
  return agentList.map((a) => {
    const report = reportOf(a.address);
    return { state: stateOf(a.status, report), report, agent: a };
  });
}

let host = null;
let asked = false;

// this computer's name and whether it is a laptop (dmi chassis types 8 to 10, 14, 31, 32), read once
export function thisComputer(cx) {
  if (!asked && !checking()) {
    asked = true;
    cx.spawn(async (cx) => {
      const out = async (cmd, args) => { try { return (await exec(cmd, args)).stdout.trim(); } catch { return ""; } };
      const name = await out("hostname", []);
      const chassis = Number(await out("cat", ["/sys/class/dmi/id/chassis_type"]));
      host = { name: name || null, laptop: [8, 9, 10, 14, 31, 32].includes(chassis) };
      setShared("dactyl.host", host);
      cx.notify();
    });
  }
  // the last answer stands in until this copy of the mod has its own
  return host ?? shared("dactyl.host") ?? { name: null, laptop: false, pending: true };
}

// an empty list: the mascot asleep, z's drifting up, the label under it
const SLEEPER = [
  ".....#####",
  "...#########......##",
  "..###########......##",
  ".#############......###",
  ".######.....###....####",
  "##########...##...#####",
  "###############.#########",
  "###############.##...####",
  "###############.############",
  ".########################",
  ".#",
  ".#######",
];
const ZED = ["####", "..#.", ".#..", "#...", "####"];

function pixels(rows, p, color) {
  let el = div().relative().flex_none().w(Math.max(...rows.map((r) => r.length)) * p).h(rows.length * p);
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length; x++) {
      if (row[x] !== "#") continue;
      const start = x;
      while (row[x + 1] === "#") x++;
      el = el.child(div().absolute().left(start * p).top(y * p).w((x - start + 1) * p).h(p).bg(color));
    }
  });
  return el;
}

// the marks at each px of the bob: where they are, how bright each one is, and the steps that show it
const BOB = [
  { top: 2, small: 0.9, big: 0.2, steps: [0] },
  { top: 1, small: 0.55, big: 0.55, steps: [1, 7] },
  { top: 0, small: 0.2, big: 0.9, steps: [2, 6] },
  { top: -1, small: 0.55, big: 0.55, steps: [3, 5] },
  { top: -2, small: 0.9, big: 0.2, steps: [4] },
];

export function asleep(t, label) {
  const still = resting();
  const zeds = ({ top, small, big }) => div().absolute().left(0).top(0).w(30).h(30)
    .child(div().absolute().left(0).top(16 + top).opacity(small).child(pixels(ZED, 2, t.dim)))
    .child(div().absolute().left(12).top(2 + top).opacity(big).child(pixels(ZED, 3, t.dim)));
  const marks = still ? [zeds(BOB[2])] : BOB.map((at) => div().absolute().left(0).top(0).h(30).overflow_hidden()
    .child(duringSlow(30, 30, (step) => at.steps.includes(step))).child(zeds(at)));
  return v_flex().w_full().items_center().gap(10).py(20)
    .child(div().relative().w(112).h(62).flex_none()
      .child(div().absolute().left(0).top(25).child(pixels(SLEEPER, 3, t.dim)))
      .child(div().absolute().left(78).top(-2).w(30).h(30).children(marks)))
    .child(div().w_full().px(12).text_center().text_size(12).text_color(t.dim).child(label));
}

const zoom = () => Number(settings()?.zoom) || 1;

// a place given in px before zoom, for a popup with no control to go under
export const placeAt = (x, y) => ({ x: x * zoom(), y: y * zoom() });

// where a popup goes under the control at bounds b: a place and bounds are in window px, a width and a gap are not
export function below(b, width, align = "left", gap = 6) {
  if (!b) return "pointer";
  const z = zoom();
  const x = align === "right" ? b.x + b.width - width * z : b.x;
  return { x: Math.max(8, x), y: b.y + b.height + gap * z };
}

// the app keeps a popup inside the window, so with the bar at the bottom this room holds it above the bar
export const aboveBar = (popup) => div().pb(layoutOptions().bar === "bottom" ? 52 : 0).child(popup);
