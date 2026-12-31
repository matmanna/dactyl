// files and folders on their way to or from another machine. the dactyl command copies them and keeps a record of each in a file
import { shared, setShared, panes, terminals, focused, notify, readTextFile, pickFiles, pickFolder, home, checking, run } from "herdr";
import { dactyl, onCore, corePath, withCore, lastLine } from "./dactyl-command.js";
import { isBrowser, tilde } from "./dactyl-bar.js";
import { onWindows } from "./dactyl-host.js";

export const TRANSFERS = "dactyl.transfers";
const EVERY = 700;
// a record that stays the same this long may have lost its program
const STILL = 60000;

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
  if (t.state === "failed" || t.state === "lost") return t.error;
  if (t.state === "done") return "";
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
  try {
    if (what.kind === "stop") {
      await command(argsOf(what));
      setShared(TRANSFERS, transfers().filter((t) => t.id !== what.id));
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
    return text === null ? null : JSON.parse(text);
  } catch {
    return t;
  }
}

const inView = (t) => panes().some((p) => p.terminal === t.terminal && p.tab === focused()?.tab);

export function watchTransfers(cx) {
  if (checking()) return;
  const still = new Map();
  const load = async () => {
    try { setShared(TRANSFERS, JSON.parse(await command(["transfers", "ls", "--json"])).transfers); } catch {}
  };
  cx.spawn(async (cx) => {
    await load();
    for (;;) {
      await cx.sleep(EVERY);
      const running = transfers().filter((t) => t.state === "running");
      if (!running.length) { still.clear(); continue; }
      const now = new Map();
      for (const t of running) now.set(t.id, await readOne(t));
      const changed = running.filter((t) => JSON.stringify(now.get(t.id)) !== JSON.stringify(t));
      for (const t of running) if (changed.includes(t) || !still.has(t.id)) still.set(t.id, Date.now());
      if (changed.length) {
        setShared(TRANSFERS, transfers().map((t) => (now.has(t.id) ? now.get(t.id) : t)).filter(Boolean));
        for (const t of changed) {
          const notice = now.get(t.id) && noticeFor(now.get(t.id), inView(t));
          if (notice) notify(notice);
        }
      } else if (running.some((t) => Date.now() - still.get(t.id) > STILL)) {
        still.clear();
        await load();
        for (const t of transfers()) {
          const notice = t.state === "lost" && running.some((r) => r.id === t.id) && noticeFor(t, false);
          if (notice) notify(notice);
        }
      }
    }
  });
}
