// Rex servers the window is connected to, as compat/rex-bridge keeps them in dactyl/rex/state
import { exec, appHome, readTextFile, checking } from "herdr";

export const rex = (...args) => exec("python3", ["-B", `${appHome()}/dactyl/rex/dactyl-rex`, ...args], { timeout: 30000 });
export const serverIdOf = (space) => /^rx([0-9a-f]{8})-/.exec(space?.id ?? "")?.[1] ?? null;

export const STATE_WORDS = {
  connected: "Connected", connecting: "Connecting...", reconnecting: "Reconnecting...",
  failed: "Not connected", disconnected: "Disconnected",
};

let list = [];
let seen = "[]";
let watching = false;
let resumed = false;

export const servers = () => list;
export const serverOf = (space) => {
  const id = serverIdOf(space);
  return id ? list.find((s) => s.id === id) ?? { id, name: "Rex server", state: "disconnected" } : null;
};
export const serverName = (id) => list.find((s) => s.id === id)?.name ?? "Rex server";

const json = async (path) => {
  try { return JSON.parse((await readTextFile(path)) ?? "null"); } catch { return null; }
};

let dir = null;

export async function loadServers() {
  // asked once, and only of a window that has the bridge installed
  dir ??= (await rex("state-dir")).stdout.trim() || null;
  if (!dir) return false;
  const found = (await json(`${dir}/servers.json`))?.servers ?? [];
  const out = await Promise.all(found.map(async (s) => {
    const status = (await json(`${dir}/${s.id}.status.json`)) ?? {};
    return { id: s.id, name: s.name, target: s.target, want: s.want, state: status.state ?? "disconnected", reason: status.reason ?? "" };
  }));
  const now = JSON.stringify(out);
  if (now === seen) return false;
  seen = now;
  list = out;
  return true;
}

// keeps servers() current for as long as the mod lives, and restarts the bridges a new window expects
export function watchServers(cx, every = 2000) {
  if (watching || checking()) return;
  watching = true;
  cx.spawn(async (cx) => {
    for (;;) {
      if (await loadServers()) cx.notify();
      if (!resumed && list.some((s) => s.want)) {
        resumed = true;
        rex("resume").catch(() => {});
      }
      await cx.sleep(every);
    }
  });
}
