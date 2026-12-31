const URL_RE = /\bhttps?:\/\/[^\s<>"'`)\]}]+/g;
const PATH_RE = /(?:^|[\s("'`=:])((?:~|\.{1,2})?\/[^\s<>"'`:()\[\]{}]+|[\w.-]+(?:\/[\w.@+-]+)+\/?|[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{0,7})(?::\d+(?::\d+)?)?/g;

// no \\server\share: looking whether that is there would sign in to a server that a program named
const WINDOWS_PATH_RE = /(?:^|[\s("'`=])((?:[A-Za-z]:|~|\.{1,2})[\\/][^\s<>"'`:()\[\]{}|?*]+|[\w.-]+(?:[\\/][\w.@+-]+)+[\\/]?|[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{0,7})(?::\d+(?::\d+)?)?/g;

const trimTail = (s) => s.replace(/[.,;:!?]+$/, "");

export function rowText(row) {
  return (row?.cells ?? []).map((c) => c.text || " ").join("").replace(/\s+$/, "");
}

// joins soft-wrapped rows so a long path or link stays whole
export function screenText(rows) {
  const lines = [];
  let cur = "";
  for (const r of rows ?? []) {
    cur += rowText(r);
    if (!r.wrapped) {
      lines.push(cur);
      cur = "";
    }
  }
  if (cur) lines.push(cur);
  return lines;
}

export function candidates(lines, windows = false) {
  const seen = new Set();
  const out = [];
  const add = (kind, value) => {
    const v = trimTail(value);
    if (!v || seen.has(v)) return;
    seen.add(v);
    out.push({ kind, value: v });
  };
  for (const line of lines) {
    const urls = [];
    for (const m of line.matchAll(URL_RE)) {
      add("url", m[0]);
      urls.push([m.index, m.index + m[0].length]);
    }
    for (const m of line.matchAll(windows ? WINDOWS_PATH_RE : PATH_RE)) {
      const at = m.index + m[0].indexOf(m[1]);
      if (urls.some(([a, b]) => at >= a && at < b)) continue;
      add("path", m[1]);
    }
  }
  return out;
}

export function resolve(path, cwd, home) {
  if (/^[A-Za-z]:[\\/]/.test(home)) {
    const text = path.replace(/\//g, "\\");
    if (/^[A-Za-z]:/.test(text)) return text;
    return text.startsWith("~\\") ? home + text.slice(1) : `${(cwd ?? "").replace(/[\\/]$/, "")}\\${text.replace(/^\.\\/, "")}`;
  }
  if (path.startsWith("~/")) return `${home}${path.slice(1)}`;
  if (path === "~") return home;
  if (path.startsWith("/")) return path;
  return `${(cwd ?? "").replace(/\/$/, "")}/${path.replace(/^\.\//, "")}`;
}

export function selectedText(rowsByIndex, sel) {
  if (!sel) return "";
  const [a, b] = [sel.start, sel.end].sort((x, y) => x.row - y.row || x.col - y.col);
  const parts = [];
  for (let r = a.row; r <= b.row; r++) {
    const row = rowsByIndex.get(r);
    if (!row) continue;
    const cells = row.cells;
    const from = r === a.row ? a.col : 0;
    const to = r === b.row ? b.col + 1 : cells.length;
    parts.push(cells.slice(from, to).map((c) => c.text || " ").join("").replace(/\s+$/, ""));
  }
  return parts.join("\n").trim();
}

export function isBinary(text) {
  return /[\u0000-\u0008\u000e-\u001f]/.test(text.slice(0, 2000));
}
