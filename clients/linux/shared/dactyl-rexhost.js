// Rex servers the window is connected to, as compat/rex-bridge keeps them in dactyl/rex/state
import { exec, appHome, readTextFile, checking, shared, setShared } from "herdr";
import { repeat } from "./dactyl-repeat.js";
import { withInput } from "./dactyl-command.js";

export const rex = (...args) => exec("python3", ["-B", `${appHome()}/dactyl/rex/dactyl-rex`, ...args], { timeout: 30000 });
export const serverIdOf = (space) => /^rx([0-9a-f]{8})-/.exec(space?.id ?? "")?.[1] ?? null;

export const STATE_WORDS = {
  connected: "Connected", connecting: "Connecting...", reconnecting: "Reconnecting...",
  failed: "Not connected", disconnected: "Disconnected",
};

const KEY = "dactyl.rex.servers";
let resumed = false;

// the top bar keeps this current for every mod, see watchServers
export const servers = () => (Array.isArray(shared(KEY)) ? shared(KEY) : []);
export const serverOf = (space) => {
  const id = serverIdOf(space);
  return id ? servers().find((s) => s.id === id) ?? { id, name: "Rex server", state: "disconnected" } : null;
};
export const serverName = (id) => servers().find((s) => s.id === id)?.name ?? "Rex server";

const json = async (path) => {
  try { return JSON.parse((await readTextFile(path)) ?? "null"); } catch { return null; }
};

// a shared value comes back with its keys in another order
const print = (list) => JSON.stringify(list.map((s) => [s.id, s.name, s.target, s.want, s.state, s.reason, s.moves]));

let dir = null;

export async function loadServers() {
  // asked once, and only of a window that has the bridge installed
  dir ??= (await rex("state-dir")).stdout.trim() || null;
  const found = (dir && (await json(`${dir}/servers.json`))?.servers) || [];
  const out = await Promise.all(found.map(async (s) => {
    const status = (await json(`${dir}/${s.id}.status.json`)) ?? {};
    return { id: s.id, name: s.name, target: s.target, want: s.want, state: status.state ?? "disconnected", reason: status.reason ?? "", moves: status.moves };
  }));
  if (print(out) === print(servers())) return false;
  setShared(KEY, out);
  return true;
}

// a move made by the bridge, which takes the window's own ids. text is the job
export async function arrange(server, text) {
  dir ??= (await rex("state-dir")).stdout.trim() || null;
  return withInput(text, (from) => exec(...from("python3", ["-B", `${appHome()}/dactyl/rex/dactyl-rex`, "arrange", server, "--state", dir]), { timeout: 90000 }));
}

// connects again to the servers that should be connected and are not. returns the names of those that still are not
export async function refreshServers() {
  const away = () => servers().filter((s) => s.want && s.state !== "connected");
  await loadServers().catch(() => {});
  if (!away().length) return [];
  await Promise.all(away().map((s) => rex("reconnect", s.id).catch(() => {})));
  await loadServers().catch(() => {});
  return away().map((s) => s.name);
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

// keeps servers() current for as long as the mod lives, and restarts the bridges a new window expects.
// one mod runs it: a changed shared value draws every mod again
export function watchServers(cx, every = 2000) {
  if (checking()) return;
  repeat(cx, every, async () => {
    try { await loadServers(); } catch {}
    if (!resumed && servers().some((s) => s.want)) {
      resumed = true;
      rex("resume").catch(() => {});
    }
  });
}
