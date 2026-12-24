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

// the ports each pane's bridge wrote down, shaped like the ports popup's own rows
export async function rexPorts(terminals) {
  const rows = [];
  for (const t of terminals) {
    const server = t.labels?.["rex.server"];
    const block = String(t.labels?.["rex.block"] ?? "").split(":").pop().replace(/[^A-Za-z0-9._+-]/g, "");
    if (!dir || !server || !block) continue;
    for (const p of (await json(`${dir}/ports-${server}-${block}.json`))?.ports ?? []) {
      const reach = ["0.0.0.0", "::", "*"].includes(p.address) ? "any" : p.address === "::1" || p.address.startsWith("127.") ? "loopback" : p.address;
      rows.push({ port: p.port, name: "", terminal: t.address, reach });
    }
  }
  return rows;
}

// keeps servers() current for as long as the mod lives, and restarts the bridges a new window expects
export function watchServers(cx, every = 2000) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    let shown = "[]";
    for (;;) {
      try { await loadServers(); } catch {}
      // a popup may have loaded the change already, so each view compares what it drew
      if (JSON.stringify(list) !== shown) {
        shown = JSON.stringify(list);
        cx.notify();
      }
      if (!resumed && list.some((s) => s.want)) {
        resumed = true;
        rex("resume").catch(() => {});
      }
      await cx.sleep(every);
    }
  });
}
