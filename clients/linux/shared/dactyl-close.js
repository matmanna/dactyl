// closing asks first when the person's setting says to; by default, when a program is running
import { run, spaces, panes, terminals, focused, setShared, layoutOptions } from "herdr";
import { endedWith } from "./dactyl-bar.js";

const SHELLS = new Set(["bash", "zsh", "fish", "sh", "dash", "ash", "ksh", "mksh", "tcsh", "csh", "nu", "elvish", "xonsh", "pwsh", "powershell.exe", "pwsh.exe", "cmd.exe"]);
const TAKES_VALUE = new Set(["--rcfile", "--init-file", "-o"]);
const TITLES = { "pane.close": "Close pane?", "tab.close": "Close tab?", "space.close": "Close session?", "terminal.kill": "Close floating pane?" };
const WINDOW = "window.close";

const base = (path) => String(path ?? "").split(/[\\/]/).pop();
const clip = (text) => (text.length > 40 ? `${text.slice(0, 37)}...` : text);

function atPrompt(args) {
  for (let i = 0; i < args.length; i++) {
    if (TAKES_VALUE.has(args[i])) i++;
    else if (!args[i].startsWith("-") || /^-[a-z]*c[a-z]*$/.test(args[i])) return false;
  }
  return true;
}

// what a terminal is running, or null for an idle shell or a finished one
export function runningName(t) {
  if (!t || t.state !== "live" || endedWith(t) !== null) return null;
  const program = t.program ?? {};
  const front = t.foreground;
  if (!front) return program.shell ? null : program.name ?? "a program";
  const argv = front.argv?.length ? front.argv : [front.name];
  const first = base(argv[0]).replace(/^-/, "");
  if (!program.agent && (SHELLS.has(first) || SHELLS.has(front.name)) && atPrompt(argv.slice(1))) return null;
  if (program.agent || (program.key && program.key !== "program" && program.key !== "shell")) return program.name;
  return clip([first, ...argv.slice(1)].join(" "));
}

export function listed(names) {
  const list = names.length > 3 ? [...names.slice(0, 2), `${names.length - 2} more`] : names;
  return list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}` : list[0];
}

export function closeBody(names) {
  return names.length > 1 ? `${listed(names)} are still running. Closing ends them.` : `${listed(names)} is still running. Closing ends it.`;
}

function idleBody(ends) {
  if (!ends) return "Nothing is running in it.";
  return ends > 1 ? "Closing ends its terminals." : "Closing ends its terminal.";
}

export function windowBody(names) {
  if (!names.length) return "Closing the window quits Dactyl. Terminals keep running.";
  return `${listed(names)} ${names.length > 1 ? "keep" : "keeps"} running after the window closes.`;
}

// when: never, shortcut (only the keyboard shortcut asks), running or always
export function asksForWindow(when, names, fromShortcut) {
  if (when === "always") return true;
  if (when === "running") return names.length > 0;
  return when !== "never" && Boolean(fromShortcut);
}

// what to run for a close, and what is running in it: { command, args, title, names }
export function closePlan(command, args, model) {
  const { spaces: list, panes: all, terminals: terms, focused: at } = model;
  const active = list.find((s) => s.active);
  const front = all.find((p) => p.focused);
  let ids = [];
  let out = { command, args: { ...args } };
  const inTabs = (tabs) => all.filter((p) => tabs.has(p.tab) && p.terminal).map((p) => p.terminal);

  if (command === "terminal.kill") ids = [args.terminal];
  else if (command === "pane.close") {
    const pane = all.find((p) => p.pane === (args.pane ?? at?.pane ?? front?.pane));
    if (pane) {
      out.args = { pane: pane.pane };
      ids = pane.terminal ? [pane.terminal] : [];
      const space = list.find((s) => s.tabs?.some((t) => t.id === pane.tab));
      // the app asks about a session's last pane whatever it runs, and takes no confirmation here
      if (space?.tabs.length === 1 && all.filter((p) => p.tab === pane.tab).length === 1) {
        out = { command: "space.close", args: { id: space.id, confirmed: true } };
      }
    }
  } else if (command === "tab.close") {
    const id = args.id ?? at?.tab ?? active?.tabs?.find((t) => t.active)?.id;
    const space = list.find((s) => s.tabs?.some((t) => t.id === id));
    if (space) {
      ids = inTabs(new Set([id]));
      out = space.tabs.length === 1
        ? { command: "space.close", args: { id: space.id, confirmed: true } }
        : { command, args: { id, confirmed: true } };
    }
  } else if (command === "space.close") {
    const space = list.find((s) => s.id === (args.id ?? at?.space ?? active?.id));
    if (space) {
      ids = inTabs(new Set(space.tabs.map((t) => t.id)));
      out.args = { id: space.id, confirmed: true };
    }
  }

  // hidden sub-agents end with their parent
  const ending = new Set(ids);
  for (let grew = true; grew;) {
    grew = false;
    for (const t of terms) {
      if (ending.has(t.address) || !ending.has(t.parent) || t.labels?.["herdr.space"]) continue;
      ending.add(t.address);
      grew = true;
    }
  }
  const names = [...ending].map((id) => runningName(terms.find((t) => t.address === id))).filter(Boolean);
  return { ...out, title: TITLES[command], names, ends: ids.length };
}

export const isClose = (command) => command in TITLES || command === WINDOW;

function ask(title, body, label, command, args) {
  setShared("dactyl.confirm", { title, body, label, command, args, at: Date.now() });
  run("mod.open", { name: "dactyl-confirm" });
  return true;
}

function askWindow(fromShortcut) {
  const names = terminals().map(runningName).filter(Boolean);
  if (!asksForWindow(layoutOptions().ask_window ?? "shortcut", names, fromShortcut)) {
    run(WINDOW);
    return false;
  }
  return ask("Close window?", windowBody(names), "Close window", WINDOW, {});
}

export function askClose(command, args = {}, fromShortcut = false) {
  if (command === WINDOW) return askWindow(fromShortcut);
  const plan = closePlan(command, args, { spaces: spaces(), panes: panes(), terminals: terminals(), focused: focused() });
  const when = layoutOptions().ask_close ?? "running";
  if (when === "never" || (when !== "always" && !plan.names.length)) {
    run(plan.command, plan.args);
    return false;
  }
  return ask(plan.title, plan.names.length ? closeBody(plan.names) : idleBody(plan.ends), "Close", plan.command, plan.args);
}
