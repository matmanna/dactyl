// opens web pages where the links setting says: a pane, or the person's own browser
import { exec, run, panes, spaces, home, shared, setShared, notify, checking } from "herdr";
import { targetFor, placeCommand, directArgs } from "./dactyl-blocks.js";
import { STARTING } from "./dactyl-bar.js";
import { dactyl, lastLine, onCore } from "./dactyl-command.js";
import { openOutside } from "./dactyl-desktop.js";
import { copied } from "./dactyl-copied.js";

// a herdr-core window has no blocks, and its list is empty. until the list is known the command line answers
const noBlocks = () => Array.isArray(shared("dactyl.blocks")) && !shared("dactyl.blocks").length;

const inTab = (tab, first) => panes().filter((p) => p.terminal && p.tab === tab)
  .sort((a, b) => (b.pane === first) - (a.pane === first)).map((p) => p.terminal);

// starts a program where a block was asked for. the window does it when dactyl cannot: in a session with no terminal yet,
// or on herdr-core, whose terminals dactyl does not see
export async function place({ argv, title }, where, to) {
  setShared(STARTING, { title, at: Date.now(), before: panes().map((p) => p.terminal) });
  const at = where.place ?? "right";
  const direct = directArgs(at, argv, to, home());
  if (direct && (await onCore()) && (await dactyl(direct, { timeout: 30000 })).code === 0) return;
  run(...placeCommand(at, argv, to));
}

// true once the page is in a pane: one in the shown tab, else a new one beside the focused pane.
// false when the caller should use the system's browser
export async function openInBrowser(url, where = {}) {
  if (checking() || noBlocks()) return false;
  const to = targetFor(panes(), spaces(), where);
  if (!to.space || to.space.machine) return false;
  try {
    const r = await dactyl(["open", url, `--among=${inTab(to.pane?.tab).join(",")}`], { timeout: 15000 });
    if (r.code !== 0) return false;
    const found = JSON.parse(r.stdout);
    if (found.problem) notify({ title: "Opened in your own browser", body: found.problem, level: "warning" });
    if (found.open === "taken") {
      const pane = panes().find((p) => p.terminal === found.terminal)?.pane;
      if (pane) run("pane.focus", { pane });
      return true;
    }
    if (found.open !== "pane") return false;
    await place(found, where, to);
    return true;
  } catch {
    return false;
  }
}

// an empty pane of the program that pages open in. null once the window has been asked to start it, else what to say
export async function startBrowser(where = {}) {
  const to = targetFor(panes(), spaces(), where);
  if (to.space?.machine) return "Pages open on this computer, so they cannot open in a session on another machine.";
  try {
    const r = await dactyl(["open", "--among="], { timeout: 30000 });
    if (r.code !== 0) return lastLine(r);
    await place(JSON.parse(r.stdout), where, to);
  } catch (e) {
    return String(e?.message ?? e);
  }
  return null;
}

// a page a script asked for, opened as a ctrl-click on a link would
export async function openLink(url, cx) {
  if (await openInBrowser(url)) return;
  if (typeof cx.open_url === "function") cx.open_url(url);
  else openOutside(url).catch(() => {});
}

const ELSEWHERE = "This session is on another machine, and its pages cannot be reached from here.";
const FAILED = { reload: "Page not reloaded", address: "Address not copied", outside: "Page not opened", pick: "No element picked", screenshot: "No screenshot made", devtools: "Devtools not opened", tool: "Page tool not started" };

// a tool of the page in the focused pane, else the first one in its tab. the pane hands the result to the agent beside it
export async function pageTool(what, more = []) {
  const to = targetFor(panes(), spaces());
  const near = inTab(to.pane?.tab, to.pane?.pane);
  try {
    if (to.space?.machine) throw new Error(ELSEWHERE);
    const r = await dactyl(["page", what, ...more, "--send", `--among=${near.join(",")}`], { timeout: 15000 });
    if (r.code !== 0) throw new Error(lastLine(r));
  } catch (e) {
    notify({ title: FAILED[what], body: String(e?.message ?? e).replace(/^./, (c) => c.toUpperCase()), level: "error" });
  }
}

// opens or closes the devtools of the page in the named pane, else in the focused one or the first in its tab
export async function pageDevtools(pane) {
  const to = targetFor(panes(), spaces(), { pane });
  try {
    if (to.space?.machine) throw new Error(ELSEWHERE);
    const r = await dactyl(["page", "devtools", "--focus", `--among=${inTab(to.pane?.tab, to.pane?.pane).join(",")}`], { timeout: 15000 });
    if (r.code !== 0) throw new Error(lastLine(r));
  } catch (e) {
    notify({ title: FAILED.devtools, body: String(e?.message ?? e).replace(/^./, (c) => c.toUpperCase()), level: "error" });
  }
}

// reload, address or outside, for the page in the focused pane, else the first one in its tab
export async function pageCommand(what, cx) {
  const to = targetFor(panes(), spaces());
  try {
    if (to.space?.machine) throw new Error(ELSEWHERE);
    const r = await dactyl(["page", what, `--among=${inTab(to.pane?.tab, to.pane?.pane).join(",")}`], { timeout: 15000 });
    if (r.code !== 0) throw new Error(lastLine(r));
    if (what !== "address") return;
    cx.write_to_clipboard(r.stdout.trim());
    if (!copied({ pane: to.pane?.pane })) notify({ title: "Address copied", body: r.stdout.trim(), level: "success", timeout: 3000 });
  } catch (e) {
    const said = String(e?.message ?? e);
    notify({ title: FAILED[what], body: said.replace(/^./, (c) => c.toUpperCase()), level: "error" });
  }
}
