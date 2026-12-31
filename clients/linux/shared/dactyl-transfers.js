// files and folders on their way to or from another machine. the dactyl command copies them and keeps a record of each in a file
import { shared, setShared, panes, terminals, focused, notify, readTextFile, pickFiles, pickFolder, home, checking, run } from "herdr";
import * as fs from "fs/promises";
import { behind } from "./dactyl-repeat.js";
import { dactyl, onCore, corePath, withCore, lastLine } from "./dactyl-command.js";
import { isBrowser, tilde } from "./dactyl-bar.js";
import { onWindows } from "./dactyl-host.js";

export const TRANSFERS = "dactyl.transfers";
const EVERY = 700;
// a record that stays the same this long may have lost its program
const STILL = 60000;
let folder = null;
// taken off the list, while what they left is still being removed
const hidden = new Set();

export const transfers = () => shared(TRANSFERS) ?? [];

// the pane of another machine's terminal, the focused one by default
export function remotePane(pane = focused()?.pane) {
  const p = panes().find((x) => x.pane === pane);
  const [machine, id] = String(p?.terminal ?? "").split("/");
  if (!id || onWindows() || isBrowser(terminals().find((t) => t.address === p.terminal))) return null;
  return { pane: p.pane, tab: p.tab, terminal: p.terminal, machine, folder: p.cwd || "~" };
}

// the topbar does it: a popup's own work ends when it closes
export const ask = (what) => run(`dactyl-topbar.transfer:${JSON.stringify(what)}`);

export const nameOf = (t) => (t.count > 1 ? `${t.count} items` : t.names[0]);

export const percent = (t) => (t.total ? Math.min(99, Math.floor((t.done * 100) / t.total)) : 0);

export function size(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let n = bytes;
  let at = 0;
  while (n >= 1000 && at < units.length - 1) { n /= 1024; at++; }
  return `${at && n < 10 ? n.toFixed(1) : Math.round(n)} ${units[at]}`;
}

export function stateLine(t) {
  if (t.state !== "running") return [t.error, t.stage && `Unfinished copy still on ${t.machine}`].filter(Boolean).join(". ");
  return t.waits ? `Connection lost, trying again. ${t.waits}` : "";
}

export function headLine(t) {
  if (t.waits) return `Connection to ${t.machine} lost, trying again`;
  return `${t.kind === "send" ? "Sending" : "Downloading"} ${nameOf(t)}${t.total ? ` ${percent(t)}%` : ""}`;
}

// a path as it was typed or copied, seen from the pane's folder
export function wantedPath(text, folder) {
  let path = text.trim();
  const quoted = /^(['"])(.*)\1$/s.exec(path);
  if (quoted) path = quoted[2];
  if (!path || path === "~" || path.startsWith("/") || path.startsWith("~/")) return path;
  return `${folder.replace(/\/+$/, "")}/${path}`;
}

export function argsOf(what) {
  if (what.kind === "stop") return ["transfers", "stop", what.id];
  const start = ["-S", what.machine, "transfers"];
  if (what.kind === "get") return [...start, "get", "--json", what.path];
  return [...start, "send", "--json", "--type", what.terminal, "--to", what.to, ...(what.kind === "drop" ? ["--drop"] : []), ...what.paths];
}

// what to say once one has ended, or null. a typed path is seen in its pane
export function noticeFor(t, seen) {
  const name = nameOf(t);
  if (t.state === "failed" || t.state === "lost") return { title: `Could not ${t.kind === "send" ? "send" : "download"} ${name}`, body: t.error ?? "", level: "error" };
  if (t.state !== "done" || (t.typed && seen)) return null;
  const body = t.paths.length > 1 ? `${t.paths.length} items in ${tilde(t.to ?? "", home()) || t.machine}` : tilde(t.paths[0] ?? "", home());
  return { title: t.kind === "send" ? `Sent ${name} to ${t.machine}` : `Downloaded ${name}`, body, level: "success", action: { name: "mod.open", args: { name: "dactyl-files" } } };
}

async function command(args) {
  const through = (await onCore()) ? undefined : withCore(await corePath());
  const r = await dactyl(args, { timeout: 60000 }, through);
  if (r.code !== 0) throw new Error(lastLine(r) || "The dactyl command failed");
  return r.stdout;
}

async function pick(what) {
  if (!what.folder) return (await pickFiles({ prompt: "Send", multiple: true })) ?? [];
  const folder = await pickFolder({ prompt: "Send" });
  return folder ? [folder] : [];
}

export async function transfer(what) {
  if (what.kind === "list") return load();
  try {
    if (what.kind === "stop") {
      await command(argsOf(what));
      // one that ran stays when something of it is still on the other machine
      const now = new Map();
      for (const t of transfers()) if (t.id === what.id) now.set(t.id, await readOne(t));
      setShared(TRANSFERS, transfers().map((t) => (now.has(t.id) ? now.get(t.id) : t)).filter(Boolean));
      return;
    }
    const paths = what.kind === "pick" ? await pick(what) : what.paths;
    if (paths && !paths.length) return;
    const made = JSON.parse(await command(argsOf({ ...what, paths })));
    setShared(TRANSFERS, [...transfers().filter((t) => t.id !== made.id), made]);
  } catch (e) {
    const title = what.kind === "get" ? "Could not start the download" : what.kind === "stop" ? "Could not stop it" : "Could not send it";
    notify({ title, body: String(e?.message ?? e), level: "error" });
  }
}

export async function readOne(t) {
  try {
    const text = await readTextFile(t.file);
    const now = text === null ? null : JSON.parse(text);
    if (now?.dismissed) hidden.add(t.file);
    return now?.dismissed ? null : now;
  } catch {
    return t;
  }
}

const inView = (t) => panes().some((p) => p.terminal === t.terminal && p.tab === focused()?.tab);

// reading the list also tries again to remove what is left on other machines
async function load() {
  try {
    const got = JSON.parse(await command(["transfers", "ls", "--json"]));
    folder = got.folder;
    setShared(TRANSFERS, got.transfers);
  } catch {}
}

// those that a terminal or another window started or took off the list. the app lets a mod list only what is in the home folder
export async function lookAround() {
  if (!folder) return;
  const known = transfers();
  let names;
  try { names = (await fs.readdir(folder)).filter((n) => n.endsWith(".json")); } catch { return; }
  const ids = new Set(names.map((n) => n.slice(0, -5)));
  const gone = new Set(known.filter((t) => t.state !== "running" && !ids.has(t.id)).map((t) => t.id));
  const added = [];
  for (const id of ids) {
    const file = `${folder}/${id}.json`;
    const t = known.some((k) => k.id === id) || hidden.has(file) ? null : await readOne({ file });
    if (t?.id) added.push(t);
  }
  if (!gone.size && !added.length) return;
  const now = transfers().filter((t) => !gone.has(t.id));
  setShared(TRANSFERS, [...now, ...added.filter((t) => !now.some((k) => k.id === t.id))]);
}

export function watchTransfers(cx) {
  if (checking()) return;
  const still = new Map();
  cx.spawn(async (cx) => {
    await load();
    for (;;) {
      await cx.sleep(EVERY);
      if (!behind()) await lookAround();
      const running = transfers().filter((t) => t.state === "running" || t.stage);
      if (!running.length) { still.clear(); continue; }
      const now = new Map();
      for (const t of running) now.set(t.id, await readOne(t));
      const changed = running.filter((t) => JSON.stringify(now.get(t.id)) !== JSON.stringify(t));
      for (const t of running) if (changed.includes(t) || !still.has(t.id)) still.set(t.id, Date.now());
      if (changed.length) {
        setShared(TRANSFERS, transfers().map((t) => (now.has(t.id) ? now.get(t.id) : t)).filter(Boolean));
        for (const t of changed) {
          const notice = t.state === "running" && now.get(t.id) && noticeFor(now.get(t.id), inView(t));
          if (notice) notify(notice);
        }
      } else if (running.some((t) => t.state === "running" && Date.now() - still.get(t.id) > STILL)) {
        still.clear();
        await load();
        for (const t of transfers()) {
          const notice = t.state === "lost" && running.some((r) => r.id === t.id && r.state === "running") && noticeFor(t, false);
          if (notice) notify(notice);
        }
      }
    }
  });
}
