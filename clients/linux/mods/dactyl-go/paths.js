const SAFE = /^[A-Za-z0-9_\/.\-+@:,%=]+$/;

export function shellQuote(path) {
  const text = String(path);
  if (text && SAFE.test(text)) return text;
  return `'${text.replace(/'/g, "'\\''")}'`;
}

// a terminal acts on control characters even inside quotes, and a file name may hold them
export function typable(path) {
  return !/[\x00-\x1f\x7f-\x9f]/.test(path);
}

export function tilde(path, home) {
  if (!home || !path) return path ?? "";
  if (path === home) return "~";
  return path.startsWith(`${home}/`) ? `~${path.slice(home.length)}` : path;
}

export function joinPath(dir, name) {
  return dir.endsWith("/") ? dir + name : `${dir}/${name}`;
}

function normalize(path) {
  const out = [];
  for (const part of path.split("/")) {
    if (!part || part === ".") continue;
    if (part === "..") out.pop();
    else out.push(part);
  }
  return `/${out.join("/")}`;
}

// a query written as a path: the folder to list and the part still being typed
export function splitTyped(query, home, cwd) {
  const q = String(query ?? "").trim();
  let full;
  if (q.startsWith("/")) full = q;
  else if (q === "~" || q.startsWith("~/")) {
    if (!home) return null;
    full = home + (q.length > 1 ? q.slice(1) : "/");
  } else if (q.startsWith("./") || q.startsWith("../") || q === "." || q === "..") {
    if (!cwd) return null;
    full = `${cwd}/${q}${q.endsWith(".") ? "/" : ""}`;
  } else return null;
  const cut = full.lastIndexOf("/");
  return { dir: normalize(full.slice(0, cut + 1)), rest: full.slice(cut + 1) };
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

export function uniq(list) {
  return [...new Set(list.filter(Boolean))];
}

export function order(query, entries, score, limit = 200) {
  const q = String(query ?? "").toLowerCase().trim().replace(/\s+/g, " ");
  if (!q) return entries.slice(0, limit).map((e) => ({ e, hits: [] }));
  const out = [];
  entries.forEach((e, i) => {
    const s = score(q, e);
    if (s) out.push({ e, hits: s.hits, score: s.score, i });
  });
  return out.sort((a, b) => b.score - a.score || a.i - b.i).slice(0, limit);
}
