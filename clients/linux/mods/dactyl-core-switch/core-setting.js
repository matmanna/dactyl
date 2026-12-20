export const SHIM = "mods/dactyl-core-switch/hc";

export function expand(path, home) {
  return path.startsWith("~/") ? `${home}/${path.slice(2)}` : path;
}

export function tilde(path, home) {
  return home && path.startsWith(home + "/") ? "~" + path.slice(home.length) : path;
}

function parse(text) {
  const s = JSON.parse(text ?? "{}");
  if (!s || typeof s !== "object" || Array.isArray(s)) throw new Error("not an object");
  return s;
}

// where: { shim, herdr, unset, home }; unset is the core the app finds with no setting
export function chosen(text, where) {
  const s = parse(text);
  if (typeof s.core !== "string" || !s.core) return { id: where.unset, path: null };
  const path = expand(s.core, where.home);
  return { id: path === where.shim ? "dactyl" : path === where.herdr ? "herdr" : "other", path };
}

export function withCore(text, id, where) {
  const s = parse(text);
  if (id === where.unset) delete s.core;
  else s.core = id === "dactyl" ? where.shim : where.herdr;
  return JSON.stringify(s, null, 2) + "\n";
}

export function serverName(comm) {
  const name = comm.trim().split("/").pop();
  if (name === "dactyl-core" || name === "dcore") return "dactyl";
  if (name === "herdr-core" || name === "hc") return "herdr";
  return null;
}
