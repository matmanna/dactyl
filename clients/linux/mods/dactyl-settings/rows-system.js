// the Agents and Server sections, and the rows about machines, files and this app
import {
  exec, hc, home, appHome, shared, spaces, terminals, machines, updates, notify, pickFolder, knownAgents,
  readTextFile, writeTextFile, checking,
} from "herdr";
import { onWindows, programName } from "./dactyl-host.js";
import { fullPath } from "./dactyl-paths.js";
import { WORKTRUNK } from "./dactyl-worktrees.js";
import { hasWorktrunk } from "./dactyl-worktrunk.js";
import { questions } from "./dactyl-system.js";
import { REPO, openStar } from "./dactyl-star.js";
import { count, uptime, versionText, debugText, resetSettings, hookText } from "./system.js";

// the agents the background reporter covers, by the program it runs
const REPORTED = ["codex", "opencode", "crush", "gemini", "amp", "pi", "omp", "aider", "droid", "goose", "qwen", "copilot", "kimi"];
const NAMES = { claude: "Claude Code", bob: "Bob" };

const json = async (run) => {
  try {
    const r = await run();
    return r.code === 0 ? JSON.parse(r.stdout) : null;
  } catch {
    return null;
  }
};

const said = (r) => (r.stderr || r.stdout).trim().split("\n").pop();

const agentsScript = (...args) => exec("python3", ["-I", `${appHome()}/dactyl/agents.py`, ...args], { timeout: 20000 });

async function server() {
  const status = await json(() => hc(["server", "status", "--json"]));
  if (!status?.pid) return null;
  const comm = await programName(status.pid).catch(() => "");
  const name = /(dactyl-core|dcore)$/.test(comm) ? "dactyl-core" : /(herdr-core|hc)$/.test(comm) ? "herdr-core" : "Server";
  return { name, version: String(status.version ?? ""), uptime: status.uptime_ms, programs: Number(status.live ?? 0) };
}

export async function loadSystem(view, cx) {
  if (checking()) return;
  const [running, found, known, worktrunk] = await Promise.all([
    server(),
    json(() => agentsScript("status")),
    knownAgents().catch(() => []),
    // on windows wt is windows terminal
    onWindows() ? false : hasWorktrunk(),
  ]);
  view.system = { server: running, hooks: found, installed: known.filter((a) => a.installed), worktrunk };
  cx.notify();
}

const localSessions = () => spaces().filter((s) => !s.machine).length;

function confirm(view, cx, title, message, action, then) {
  view.openPick(cx, {
    title, message, confirm: true, value: "no",
    typed: () => [{ value: "no", label: "Cancel" }, { value: "yes", label: action }],
    set: (cx, v) => { if (v === "yes") cx.spawn((cx) => then(cx)); },
  });
}

async function attempt(title, work) {
  try {
    const r = await work();
    if (r && r.code !== 0) throw new Error(said(r));
    return true;
  } catch (e) {
    notify({ title, body: String(e?.message ?? e), level: "error" });
    return false;
  }
}

function agentRows(view, add) {
  const system = view.system;
  if (!system) return add("agents", "agents-loading", "Looking for agents", { type: "info" });
  const found = system.installed;
  const status = system.hooks;
  if (!status) return add("agents", "agents-none", "Agent integrations", { type: "info", shown: "Not available" }, { note: "Run Dactyl's setup again to manage them here", words: "hook resume" });
  const share = status.share;
  for (const [key, title, note] of [
    ["claude", "Reopen Claude Code after a restart", "A hook in Claude Code's settings"],
    ["bob", "Status and reopening for Bob", "Hooks in Bob's settings"],
  ]) {
    const agent = status.agents[key];
    const words = "agent hook integration resume claude bob";
    if (!agent.present) add("agents", `agent-${key}`, title, { type: "info", shown: "Not found" }, { words });
    else if (!agent.ready || !agent.readable) add("agents", `agent-${key}`, title, { type: "info", shown: "Not available" }, { note: agent.readable ? "Run Dactyl's setup again" : `${agent.file} is not valid JSON`, words });
    else add("agents", `agent-${key}`, title, {
      type: "switch", value: agent.on,
      set: (cx, on) => confirm(view, cx, on ? `Turn on for ${NAMES[key]}?` : `Turn off for ${NAMES[key]}?`, hookText(NAMES[key], agent, share, on), on ? "Add the hooks" : "Remove the hooks", async (cx) => {
        await attempt("Not changed", () => agentsScript(on ? "on" : "off", key));
        await loadSystem(view, cx);
      }),
    }, { note, words });
  }
  const reported = found.filter((a) => REPORTED.includes(a.run[0].split("/").pop()));
  const names = reported.map((a) => a.name).join(", ");
  const note = names ? `Found: ${names}` : "None of the agents it covers was found";
  if (status.reporter.ready) add("agents", "reporter", "Reopen other agents after a restart", {
    type: "switch", value: status.reporter.on,
    set: (cx, on) => cx.spawn(async (cx) => {
      await attempt("Not changed", () => agentsScript(on ? "on" : "off", "reporter"));
      await loadSystem(view, cx);
    }),
  }, { note, words: "agent resume background service codex opencode gemini" });
  else add("agents", "reporter", "Reopen other agents after a restart", { type: "info", shown: "Not installed" }, { note, words: "agent resume" });
  const rest = found.filter((a) => !reported.includes(a) && !["claude", "bob"].includes(a.run[0].split("/").pop()));
  if (rest.length) add("agents", "agents-other", "Found without an integration", { type: "info" }, { note: rest.map((a) => a.name).join(", "), words: "agent" });
}

function serverRows(view, add) {
  const running = view.system?.server;
  const note = !view.system ? "" : running
    ? `Version ${running.version}, running for ${uptime(running.uptime)}. ${count(localSessions(), "session")}, ${count(running.programs, "running program")}.`
    : "Not running";
  add("server", "server", running?.name ?? "Terminal server", { type: "button", label: "Change", press: (cx) => view.command(cx, "mod.open", { name: "dactyl-core-switch" }) },
    { note, words: "core dactyl-core herdr-core backend version uptime" });
}

function machineRows(view, rows) {
  for (const row of rows) {
    const m = machines().find((m) => m.name && row.id === `machine-${m.name}`);
    if (!m) continue;
    const name = m.name;
    Object.assign(row, {
      note: row.shown, type: "button", label: "Manage",
      press: (cx) => view.openPick(cx, {
        title: name, value: undefined,
        options: [{ value: "rename", label: "Rename" }, { value: "remove", label: "Remove" }],
        set: (cx, v) => {
          if (v === "remove") return confirm(view, cx, `Remove ${name}?`, "It is forgotten here. Programs running on it keep running. To change its address, remove it and add it again.", "Remove",
            () => attempt("Not removed", () => hc(["machine", "rm", name])));
          view.openPick(cx, {
            title: `Rename ${name}`, message: "Type the new name, then press Enter", value: undefined,
            typed: (q) => (q && q !== name ? [{ value: q, label: `Rename to ${q}` }] : []),
            set: (cx, to) => cx.spawn(() => attempt("Not renamed", () => hc(["machine", "rename", name, to]))),
          });
        },
      }),
    });
  }
  const more = rows.find((r) => r.id === "edit_machines");
  if (more) Object.assign(more, { title: "Update or log in", words: "manage machine address" });
}

function fileRows(view, add) {
  const folder = view.read("worktrees.directory", "");
  const set = (cx, v) => view.save(cx, "worktrees.directory", v);
  const theirs = { value: WORKTRUNK, label: "Where Worktrunk puts them" };
  const offered = view.system?.worktrunk || folder === WORKTRUNK;
  add("terminal", "worktrees", "Folder for new worktrees", {
    type: "pick", value: folder || undefined, shown: folder === WORKTRUNK ? theirs.label : folder || "Beside the repository",
    message: "Type a full path, or choose a folder. A folder set in git's dactyl.worktrees comes first.",
    typed: (q) => [
      ...(fullPath(q, onWindows()) ? [{ value: q, label: `Use ${q}` }] : []),
      ...(q ? [] : [{ value: undefined, label: "Beside the repository" }, ...(offered ? [theirs] : []), { value: "choose", label: "Choose a folder…" }]),
    ],
    set: (cx, v) => {
      if (v !== "choose") return set(cx, v);
      cx.spawn(async (cx) => {
        try {
          const picked = await pickFolder({ prompt: "Use folder" });
          if (picked) set(cx, picked);
        } catch (e) {
          notify({ title: "No folder picker", body: "Type the path instead", level: "error" });
        }
      });
    },
  }, { words: "git worktree directory branch checkout path worktrunk wt" });
}

const out = async (command, args) => {
  try {
    return (await exec(command, args, { timeout: 8000 })).stdout.trim();
  } catch {
    return "";
  }
};

async function details(view, debug) {
  const running = await server();
  const versions = { dactyl: view.version, app: updates()?.app?.version, server: running };
  if (!debug) return versionText(versions);
  const windows = onWindows();
  const [system, env, status] = await Promise.all([
    windows ? out("cmd", ["/d", "/c", "ver"]).then((said) => `Windows ${/\d+(\.\d+)+/.exec(said)?.[0] ?? ""} ${process.arch}`) : out("uname", ["-srm"]),
    windows ? "" : out("sh", ["-c", 'printf "%s\\n%s" "${XDG_CURRENT_DESKTOP:-}" "${XDG_SESSION_TYPE:-}"']),
    json(() => exec(...questions(home(), appHome()).status, { timeout: 8000 })),
  ]);
  const [desktop, session] = windows ? [null, null] : env.split("\n");
  return debugText({
    ...versions, system, desktop, session, layout: shared("layout"), sessions: localSessions(),
    programs: running?.programs ?? terminals().filter((t) => !String(t.address).includes("/")).length,
    machines: machines().filter((m) => m.name).length, errors: status?.errors?.length ?? 0,
  });
}

async function reset(view, cx) {
  await view.writing;
  const file = `${appHome()}/settings.json`;
  const stamp = new Date().toISOString().replace(/\D/g, "").slice(0, 14);
  const done = await attempt("Not reset", async () => {
    const before = await readTextFile(file);
    if (before !== null) await writeTextFile(`${file}.bak-${stamp}`, before, null);
    let person = {};
    try { person = JSON.parse(before ?? "{}") ?? {}; } catch {}
    const kept = resetSettings(person);
    await writeTextFile(file, JSON.stringify(kept, null, 2) + "\n", before);
    view.person = kept;
  });
  if (!done) return;
  await view.readTheme();
  notify({ title: "Settings reset", body: `The old file is settings.json.bak-${stamp}`, level: "success" });
  cx.notify();
}

function aboutRows(view, add) {
  const copy = (id, title, debug, note) => add("about", id, title, {
    type: "button", label: view.copied === id ? "Copied" : "Copy",
    press: (cx) => cx.spawn(async (cx) => {
      cx.write_to_clipboard(await details(view, debug));
      view.copied = id;
      cx.notify();
      await cx.sleep(1500);
      if (view.copied === id) view.copied = null;
      cx.notify();
    }),
  }, { note, words: "clipboard bug report support" });
  const link = (id, title, url, words) => add("about", id, title, { type: "button", label: "Open page", press: (cx) => cx.open_url(url) }, { words });
  copy("copy_version", "Version details", false);
  copy("copy_debug", "Debug details", true, "Versions, system and counts. No names, paths or addresses.");
  link("source", "Source code", REPO, "github repository");
  add("about", "star", "Star Dactyl on GitHub", { type: "button", label: "Open page", press: openStar }, { words: "support repository" });
  link("license", "License", `${REPO}/blob/main/LICENSE`, "mit legal");
  link("problem", "Report a problem", `${REPO}/issues`, "bug issue feedback");
  add("about", "reset", "Reset settings", {
    type: "button", label: "Reset",
    press: (cx) => confirm(view, cx, "Reset settings?", "Settings go back to their defaults. A copy of the old file is kept. Shortcuts, the theme and the server choice stay.", "Reset", (cx) => reset(view, cx)),
  }, { words: "default restore factory" });
}

export function systemRows(view, rows, add) {
  agentRows(view, add);
  serverRows(view, add);
  machineRows(view, rows);
  fileRows(view, add);
  aboutRows(view, add);
  return rows;
}
