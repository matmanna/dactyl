export function bucket(n) {
  if (!(n > 0)) return "0";
  if (n === 1) return "1";
  if (n <= 5) return "2-5";
  return n <= 20 ? "6-20" : "21+";
}

const weekOf = (day) => Math.floor((Date.parse(`${day}T00:00:00Z`) / 86400000 + 3) / 7);

// lets the server count weekly and monthly use without an id for the install
export function firsts(last, today) {
  if (!last) return ["ever", "month", "week"];
  const out = [];
  if (last.slice(0, 7) !== today.slice(0, 7)) out.push("month");
  if (weekOf(last) !== weekOf(today)) out.push("week");
  return out;
}

const NAMES = { x86_64: "x64", aarch64: "arm64", macos: "darwin", windows: "win32" };

export function buildReport({ dactyl, app, os, arch, counts, features, last, today }) {
  return {
    v: 2,
    dactyl: dactyl ?? "unknown",
    app: app ?? "unknown",
    os: NAMES[os] ?? os,
    arch: NAMES[arch] ?? arch,
    counts: Object.fromEntries(Object.entries(counts).map(([k, n]) => [k, bucket(n)])),
    features,
    first: firsts(last, today),
  };
}
