// a windows path begins with a drive or with \\, and git writes it with /. a backslash is part of a name anywhere else
export const windowsPath = (path) => /^([A-Za-z]:[\\/]|\\\\)/.test(path ?? "");
export const comparable = (path) => backslashed(path).toLowerCase();
export const backslashed = (path) => path.replace(/\//g, "\\");
export const native = (path) => (windowsPath(path) ? backslashed(path) : path);
const slashed = (path) => (windowsPath(path) ? path.replace(/\\/g, "/") : path);

export const isAbsolute = (path, windows) => (windows ? windowsPath(path) : path.startsWith("/"));
export const samePath = (a, b) => (windowsPath(a) && windowsPath(b) ? comparable(a) === comparable(b) : a === b);

export function within(folder, path) {
  const [f, p, sep] = windowsPath(folder) ? [comparable(folder), comparable(path ?? ""), "\\"] : [folder, String(path ?? ""), "/"];
  // the top of a drive ends with its separator already
  return p === f || p.startsWith(f.endsWith(sep) ? f : `${f}${sep}`);
}

export function joinPath(dir, name) {
  const sep = windowsPath(dir) ? "\\" : "/";
  return dir.endsWith(sep) ? dir + name : `${dir}${sep}${name}`;
}

// the folder a path is in and its last part, the folder with / in it
export function splitPath(path) {
  const text = slashed(path);
  const cut = text.lastIndexOf("/");
  return [text.slice(0, cut), text.slice(cut + 1)];
}

// a folder written out in full, as a setting takes it
export const fullPath = (text, windows) => (windows ? /^(~[\\/]|[A-Za-z]:[\\/]|\\\\)./ : /^(~\/|\/)./).test(text);

// zsh reads =name as the path of a command
const SAFE = /^(?!=)[A-Za-z0-9_\/.\-+@:,%=]+$/;

export function shellQuote(path) {
  const text = String(path);
  if (text && SAFE.test(text)) return text;
  return `'${text.replace(/'/g, "'\\''")}'`;
}

const POWERSHELL = /^(pwsh|powershell)$/i;
const UNIX_SHELL = /^(ba|z|fi|da|k)?sh$/i;
const CMD = /^cmd$/i;
const SAFE_ON_WINDOWS = /^[A-Za-z0-9_.\\][A-Za-z0-9_.\\:~+-]*$/;
// these read \U in the quotes of cmd as a character
const QUOTED = {
  nu: (path) => (path.includes("'") ? `"${path.replace(/\\/g, "\\\\")}"` : `'${path}'`),
  elvish: (path) => `'${path.replace(/'/g, "''")}'`,
  // a raw string cannot end with a backslash
  xonsh: (path) => { const p = path.replace(/([^:])\\+$/, "$1"); return p.endsWith("\\") ? p : p.includes("'") ? `r"${p}"` : `r'${p}'`; },
};

// shell: the program that reads it, by name. one that is no shell gets the quotes of cmd
export function windowsQuote(path, shell = "") {
  // git can list one from another system, and it would end the quotes
  if (path.includes('"')) throw new Error('Windows has no path with " in it');
  if (UNIX_SHELL.test(shell)) return shellQuote(path);
  const quoted = QUOTED[shell.toLowerCase()];
  if (quoted) return quoted(path);
  if (SAFE_ON_WINDOWS.test(path)) return path;
  // powershell ends a quoted text at a curly quote too
  return POWERSHELL.test(shell) ? `'${path.replace(/['\u2018-\u201b]/g, "$&$&")}'` : `"${path}"`;
}

export function windowsCd(path, shell = "") {
  const quoted = windowsQuote(path, shell);
  if (UNIX_SHELL.test(shell)) return `cd -- ${quoted}`;
  // [ and ] are a pattern in a path that is not said to be literal
  if (POWERSHELL.test(shell)) return `cd -LiteralPath ${quoted}`;
  return CMD.test(shell) ? `cd /d ${quoted}` : `cd ${quoted}`;
}

// a terminal acts on control characters even inside quotes, and a file name may hold them
export function typable(path) {
  return !/[\x00-\x1f\x7f-\x9f]/.test(path);
}

// why a path is not typed into a terminal, or ""
export function notTyped(path, windows = false, shell = "") {
  if (!typable(path)) return "Its name holds control characters.";
  if (!windows) return "";
  if (path.includes('"')) return 'Its name holds a ", which no path has on Windows.';
  return CMD.test(shell) && /%[^%]+%/.test(path) ? "cmd would replace the part of its name between the % signs." : "";
}

const resolved = (path, sep) => {
  const out = [];
  for (const part of path.split(sep)) {
    if (!part || part === ".") continue;
    if (part === "..") out.pop();
    else out.push(part);
  }
  return sep + out.join(sep);
};

export function normalize(path) {
  if (!windowsPath(path)) return resolved(path, "/");
  const [root] = /^([A-Za-z]:|\\\\[^\\]*(\\[^\\]*)?)/.exec(path);
  return root + resolved(path.slice(root.length), "\\");
}

function typedOnWindows(text, home, cwd) {
  const q = text.replace(/\//g, "\\");
  if (/^[A-Za-z]:/.test(q)) return q.replace(/^(..)\\?/, "$1\\");
  if (q.startsWith("\\\\")) return q;
  if (q.startsWith("\\")) return (/^[A-Za-z]:/.exec(cwd ?? "") ?? /^[A-Za-z]:/.exec(home) ?? [""])[0] + q;
  if (q === "~" || q.startsWith("~\\")) return home + (q.slice(1) || "\\");
  if (/^\.\.?(\\|$)/.test(q)) return cwd ? `${native(cwd)}\\${q}${q.endsWith(".") ? "\\" : ""}` : null;
  return null;
}

function typedOnUnix(q, home, cwd) {
  if (q.startsWith("/")) return q;
  if (q === "~" || q.startsWith("~/")) return home ? home + (q.length > 1 ? q.slice(1) : "/") : null;
  if (q.startsWith("./") || q.startsWith("../") || q === "." || q === "..") return cwd ? `${cwd}/${q}${q.endsWith(".") ? "/" : ""}` : null;
  return null;
}

// a query written as a path: the folder to list and the part still being typed
export function splitTyped(query, home, cwd) {
  const windows = windowsPath(home);
  const full = (windows ? typedOnWindows : typedOnUnix)(String(query ?? "").trim(), home, cwd);
  if (!full) return null;
  const cut = full.lastIndexOf(windows ? "\\" : "/") + 1;
  return { dir: normalize(full.slice(0, cut)), rest: full.slice(cut) };
}

export function parseLs(stdout, max = 2000) {
  const out = [];
  for (const line of String(stdout ?? "").split("\n")) {
    if (!line || line === "./" || line === "../") continue;
    const dir = line.endsWith("/");
    out.push({ name: dir ? line.slice(0, -1) : line, dir });
    if (out.length >= max) break;
  }
  return out;
}

// what DIR in dactyl-host.js prints: the folders, a line with /, the files
export function parseDir(stdout, max = 2000) {
  const names = String(stdout ?? "").split(/\r?\n/).filter(Boolean);
  const cut = names.findIndex((n) => n.trim() === "/");
  return names.map((name, i) => ({ name, dir: i < cut })).filter((_x, i) => i !== cut).slice(0, max);
}
