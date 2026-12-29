// opens a page in Dactyl's browser pane
import { exec, run, panes, spaces, terminals, shared, setShared, checking } from "herdr";
import { targetFor, placeCommand } from "./dactyl-blocks.js";
import { isBrowser, STARTING } from "./dactyl-bar.js";
import { dactyl } from "./dactyl-command.js";
import { openOutside } from "./dactyl-desktop.js";

const BROWSER = "dev.dactyl.browser";
const LINKS_IN_PANE = "dactyl.links.pane";
// the list is filled by the first mod that shows blocks. until then the command line answers
const missing = () => Array.isArray(shared("dactyl.blocks")) && !shared("dactyl.blocks").some((b) => b.flavor === BROWSER && !b.reason);

// true once the page is in a browser pane: the one in the shown tab, else a new one beside the focused pane.
// false when the caller should use the system's browser
export async function openInBrowser(url, where = {}) {
  if (checking() || shared(LINKS_IN_PANE) === false || missing()) return false;
  const to = targetFor(panes(), spaces(), where);
  if (!to.space || to.space.machine) return false;
  try {
    const r = await dactyl(["browser", url, "--print"], { timeout: 10000 });
    if (r.code !== 0) return false;
    const { argv } = JSON.parse(r.stdout);
    const all = terminals();
    for (const p of panes().filter((p) => p.terminal && p.tab === to.pane?.tab)) {
      const terminal = all.find((t) => t.address === p.terminal);
      if (!isBrowser(terminal)) continue;
      // started from a shell, the browser is the pane's foreground program and the shell is its first
      const pid = Number((terminal.foreground?.name === "dactyl-browser" && terminal.foreground.pid) || terminal.pid);
      if (!pid) continue;
      const took = await exec(argv[0], ["open", "--to", String(pid), argv[1]], { timeout: 10000 }).catch(() => null);
      if (took?.code !== 0) continue;
      run("pane.focus", { pane: p.pane });
      return true;
    }
    setShared(STARTING, { title: "Browser", at: Date.now(), before: panes().map((p) => p.terminal) });
    run(...placeCommand(where.place ?? "right", argv, to));
    return true;
  } catch {
    return false;
  }
}

// a page a script asked for, opened as a ctrl-click on a link would
export async function openLink(url, cx) {
  if (await openInBrowser(url)) return;
  if (typeof cx.open_url === "function") cx.open_url(url);
  else openOutside(url).catch(() => {});
}
