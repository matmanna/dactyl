import { windowsPath, comparable } from "./dactyl-paths.js";

// at start the window draws before it has the sessions, and an empty list then says nothing
export const listComing = (machines) => machines.some((m) => m.layout === "loading");

// each tab is listed in one place: under its session in the sidebar, or else in the bar
export function tabsInBar({ always, shown, activity, session, unlisted }) {
  return always || !shown || activity || (Boolean(session) && unlisted === session);
}

// the shown session, when the open sidebar leaves its tabs out: folded, or inside a folded group
export function unlistedSession(session, folded, groupFolded) {
  if (!session) return null;
  return groupFolded || (folded && (session.tabs ?? []).length > 1) ? session.id : null;
}

// what a pane is called: its own name, its program, a title that says something
export function paneLabel(p) {
  const title = p.title && p.title !== p.terminal && !/^t\d+$/.test(p.title) ? p.title : null;
  return p.name || blockTitle(p) || p.program?.name || title || "terminal";
}

// the block's own label, else what it was started with: the label comes a moment after the pane
export function pluginTitle(terminal) {
  const label = terminal?.labels?.["dactyl.block"];
  if (label) return label;
  const argv = terminal?.argv ?? [];
  const at = argv.findIndex((a) => /(^|\/)plugins\.py$/.test(a));
  return at >= 0 && argv[at + 1] === "run" && argv[at + 3] === "--title" ? argv[at + 4] || null : null;
}

// the exit code of a program that ended in a terminal kept to show its last screen (held in compat/rex-lua/rexlayout.py), or null
export function endedWith(terminal) {
  const [code, pid] = (terminal?.labels?.["rex.ended"] ?? "").split(" ");
  return terminal?.state === "live" && /^\d+$/.test(code) && Number(pid) === Number(terminal.pid ?? pid) ? Number(code) : null;
}

export const endedText = (code) => (code ? `Exited ${code}` : "Finished");

export const STARTING = "dactyl.blocks.starting";

// a pane that runs Dactyl's browser: by the name core reports, or by what the pane or the program in front was started with
const isPage = (word) => /(^|\/)dactyl-browser$/.test(word);
// the file an editor has open is an argument too, so only what runs scripts may name one
const runsScripts = (word) => /(^|\/)([Pp]ython[\d.]*|env|(ba|da|z|fi|k)?sh)$/.test(word);
const startsPage = ([program, ...rest], far) => isPage(program) || runsScripts(program) && rest.slice(0, far).some(isPage);
export const isBrowser = (terminal) => terminal?.foreground?.name === "dactyl-browser"
  || startsPage(terminal?.foreground?.argv ?? [], 1) || startsPage(terminal?.argv ?? []);

// what the program in front said with `dactyl page state`: loading, ready, or null when it shows no page
export function pageState(terminal) {
  if (terminal?.state && terminal.state !== "live") return null;
  const [state, pid] = (terminal?.labels?.["dactyl.page"] ?? "").split(" ");
  if (state && Number(pid) === Number(terminal.foreground?.pid ?? terminal.pid)) return state;
  return isBrowser(terminal) ? "ready" : null;
}

// a plugin block is labelled with its title. a lua block's runner sets it as the terminal title, which says more than the runner's name
export const blockTitle = (p) => p?.labels?.["dactyl.block"] || (p?.program?.key === "dactyl-block" && p.title !== p.terminal && p.title) || null;

// herdr-app dismisses a popup on the press outside it, before the button under the press hears of it
export function dismissedByThisPress(record, of, now) {
  return Boolean(record?.at) && now - record.at < 200 && (record.of ?? null) === (of ?? null);
}

export function tilde(path, home) {
  if (!home || !path) return path ?? "";
  if (path === home) return "~";
  if (windowsPath(home)) {
    const inside = comparable(path.slice(0, home.length)) === comparable(home) && /^([\\/]|$)/.test(path.slice(home.length));
    return inside ? `~${path.slice(home.length)}` : path;
  }
  return path.startsWith(`${home}/`) ? `~${path.slice(home.length)}` : path;
}

export function folderName(path) {
  const text = String(path ?? "");
  return text.split(windowsPath(text) ? /[\\/]/ : "/").filter(Boolean).pop() ?? "";
}

// where a session is: the folder of its first terminal, which an unnamed session is also named after
export function folderNow(space, byTab) {
  for (const tab of space.tabs ?? []) {
    const first = byTab.get(tab.id)?.find((p) => p.terminal);
    if (!first) continue;
    // the local stand-in for a terminal on a rex server stays in /, which core reads on macos until the server's folder is reported
    return first.cwd && !(first.cwd === "/" && /^rx[0-9a-f]{8}-/.test(space.id)) ? first.cwd : space.folder;
  }
  return space.folder;
}

// the sessions to list. one of this computer with a tab on a machine is listed by that machine's dactyl-core too, under the same id
export function eachOnce(spaces) {
  const here = new Set(spaces.filter((s) => !s.machine).map((s) => s.id));
  return spaces.filter((s) => !s.machine || s.active || !here.has(s.id.slice(s.machine.length + 1)));
}
