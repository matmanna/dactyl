// macos hides the environment of its own programs, its shells among them: a terminal that runs is marked with -
const MAC_LIST = `
if [ "$(uname -s)" = Darwin ]; then
  PATH=$PATH:/usr/sbin:/sbin
  export LC_ALL=C
  command -v lsof >/dev/null 2>&1 || { echo "lsof is not installed on this machine" >&2; exit 127; }
  # lsof also ends with 1 when nothing listens
  out=$(lsof -nP +c 0 -iTCP -sTCP:LISTEN -Fpcn 2>/dev/null | awk '
    /^p/ { pid = substr($0, 2) }
    /^c/ { name = substr($0, 2); gsub(/\\\\x20/, " ", name); gsub(/"/, "", name) }
    /^n/ { print "LISTEN 0 0 " substr($0, 2) " - users:((\\"" name "\\",pid=" pid ",fd=0))" }')
  printf '%s\\n' "$out" | sed 's/^/L /'
  pids=$(printf '%s\\n' "$out" | sed -n 's/.*,pid=\\([0-9]*\\),fd=0))$/\\1/p' | sort -u)
  { ps -A -o pid= -o ppid= | sed 's/^/U /'
    ps -Eww -o pid= -o command= -p "$(echo "$@" $pids | tr ' ' ',')" 2>/dev/null | sed 's/^/E /'
  } | awk -v terms="$*" -v pids="$(echo $pids)" '
    function value(name,  at, text) {
      at = match($0, " (HC|DC)_TERMINAL_" name "=")
      if (!at) return ""
      text = substr($0, at + RLENGTH)
      # ps puts one space between variables, and a path can have some too
      if (match(text, / [A-Za-z_][A-Za-z0-9_]*=/)) text = substr(text, 1, RSTART - 1)
      return text
    }
    $1 == "U" { up[$2] = $3 }
    $1 == "E" && !($2 in id) { id[$2] = value("ID"); socket[$2] = value("SOCKET") }
    END {
      n = split(terms, list, " ")
      for (i = 1; i <= n; i++) print "T|" list[i] "|" (id[list[i]] == "" && (list[i] in up) ? "-" : id[list[i]]) "|" socket[list[i]]
      n = split(pids, list, " ")
      for (i = 1; i <= n; i++) {
        chain = ""
        p = list[i]
        for (c = 0; p + 0 > 1 && c < 40; c++) { chain = chain "," p; p = up[p] }
        print "P|" list[i] "|" chain "|" id[list[i]] "|" socket[list[i]]
      }
    }'
  exit 0
fi
`;

// args: terminal pids. prints T|pid|id|socket, L <ss line> and P|pid|,ancestors|id|socket lines
export const LIST = `${MAC_LIST}
command -v ss >/dev/null 2>&1 || { echo "ss is not installed on this machine" >&2; exit 127; }
env_of() { tr '\\0' '\\n' < "/proc/$1/environ" 2>/dev/null | sed -n -e "s/^HC_TERMINAL_$2=//p" -e "s/^DC_TERMINAL_$2=//p" | head -n 1; }
out=$(ss -ltnpH 2>&1) || { printf '%s\\n' "$out" >&2; exit 1; }
printf '%s\\n' "$out" | sed 's/^/L /'
pids=$(printf '%s\\n' "$out" | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u)
# busybox grep has no -z, so it takes the loops below
if printf 'a\\0b' | grep -qazE '^b' 2>/dev/null; then
  files=; for p in "$@" $pids; do files="$files /proc/$p/environ"; done
  rows=$(LC_ALL=C grep -azHE '^(HC|DC)_TERMINAL_(ID|SOCKET)=' $files /dev/null 2>/dev/null | tr '\\0' '\\n' |
    LC_ALL=C awk -v terms="$*" -v pids="$(echo $pids)" '
    function row(kind, pid, chain) { print kind "|" pid "|" chain env[pid, "ID"] "|" env[pid, "SOCKET"] }
    function parent(pid,  file, line, found) {
      file = "/proc/" pid "/stat"
      while ((getline line < file) > 0) if (sub(/^.*\\) [A-Za-z] /, "", line)) found = line + 0
      close(file)
      return found
    }
    /^\\/proc\\/[0-9]+\\/environ:(HC|DC)_TERMINAL_(ID|SOCKET)=/ {
      split($0, path, "/")
      eq = index($0, "=")
      name = substr($0, 1, eq - 1)
      sub(/^.*_/, "", name)
      if (!((path[3], name) in env)) env[path[3], name] = substr($0, eq + 1)
    }
    END {
      n = split(terms, list, " ")
      for (i = 1; i <= n; i++) row("T", list[i], "")
      n = split(pids, list, " ")
      for (i = 1; i <= n; i++) {
        chain = ""
        p = list[i]
        for (c = 0; p + 0 > 1 && c < 40; c++) {
          chain = chain "," p
          if (!(p in up)) up[p] = parent(p)
          p = up[p]
        }
        row("P", list[i], chain "|")
      }
    }') && { printf '%s\\n' "$rows"; exit 0; }
fi
for t in "$@"; do printf 'T|%s|%s|%s\\n' "$t" "$(env_of "$t" ID)" "$(env_of "$t" SOCKET)"; done
for pid in $pids; do
  chain=; p=$pid; n=0
  while [ -n "$p" ] && [ "$p" -gt 1 ] && [ "$n" -lt 40 ]; do
    chain="$chain,$p"
    p=$(sed -n 's/^.*) [A-Za-z] \\([0-9][0-9]*\\) .*$/\\1/p' "/proc/$p/stat" 2>/dev/null)
    n=$((n+1))
  done
  printf 'P|%s|%s|%s|%s\\n' "$pid" "$chain" "$(env_of "$pid" ID)" "$(env_of "$pid" SOCKET)"
done
`;

// args: log file, then the command. prints its pid; setsid keeps it running when the app exits
export const START = `
log=$1; shift
mkdir -p "$(dirname "$log")"
if command -v setsid >/dev/null 2>&1; then
  setsid sh -c 'echo $$; exec "$@" >"$0" 2>&1 </dev/null' "$log" "$@" &
else
  python3 -I -c 'import os, sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])' sh -c 'echo $$; exec "$@" >"$0" 2>&1 </dev/null' "$log" "$@" &
fi
`;

const STARTED = `
if [ "$(uname -s)" = Darwin ]; then
  PATH=$PATH:/usr/sbin:/sbin
  started() { LC_ALL=C ps -o lstart= -p "$1" 2>/dev/null | sed 's/ *$//'; }
  listens() { [ -n "$(lsof -nP -a -p "$1" -iTCP:"$2" -sTCP:LISTEN -t 2>/dev/null)" ]; }
else
  started() { sed -n 's/^.*) //p' "/proc/$1/stat" 2>/dev/null | cut -d' ' -f20; }
  listens() { ss -ltnpH "sport = :$2" 2>/dev/null | grep -q "pid=$1,"; }
fi
`;

// args: pid:local:log per forward. prints pid|start time|listening|last log line
export const STATUS = `${STARTED}
for f in "$@"; do
  pid=\${f%%:*}; rest=\${f#*:}; port=\${rest%%:*}; log=\${rest#*:}
  start=$(started "$pid")
  up=0
  [ -n "$start" ] && listens "$pid" "$port" && up=1
  printf '%s|%s|%s|%s\\n' "$pid" "$start" "$up" "$(tail -n 1 "$log" 2>/dev/null | tr -d '|')"
done
`;

// args: pid, start time, log file. the start time guards against a reused pid
export const STOP = `${STARTED}
start=$(started "$1")
[ -n "$start" ] && [ "$start" = "$2" ] && kill "$1"
rm -f "$3"
exit 0
`;

function splitAddress(local) {
  const i = local.lastIndexOf(":");
  if (i < 0) return null;
  const port = Number(local.slice(i + 1));
  if (!Number.isInteger(port) || port < 1 || port > 65535) return null;
  const host = local.slice(0, i).replace(/^\[|\]$/g, "").replace(/%.*$/, "");
  return { host, port };
}

const ANY = new Set(["*", "0.0.0.0", "::"]);
const isLoopback = (host) => host === "::1" || host.startsWith("127.") || host === "::ffff:127.0.0.1";

// reach: "loopback", "any", or the one address it is bound to
function reachOf(host) {
  return ANY.has(host) ? "any" : isLoopback(host) ? "loopback" : host;
}

export function parseListing(stdout) {
  const terminals = [];
  const listeners = [];
  const procs = new Map();
  for (const line of String(stdout ?? "").split("\n")) {
    if (line.startsWith("T|")) {
      const [, pid, id, socket] = line.split("|");
      terminals.push({ pid: Number(pid), id: id ?? "", socket: socket ?? "" });
    } else if (line.startsWith("P|")) {
      const [, pid, chain, id, socket] = line.split("|");
      procs.set(Number(pid), { chain: (chain ?? "").split(",").filter(Boolean).map(Number), id: id ?? "", socket: socket ?? "" });
    } else if (line.startsWith("L ")) {
      const f = line.slice(2).trim().split(/\s+/);
      const at = splitAddress(f[3] ?? "");
      const users = f.slice(5).join(" ");
      const pid = Number(/pid=(\d+)/.exec(users)?.[1] ?? 0);
      if (!at || !pid) continue;
      listeners.push({ ...at, pid, name: /\(\("([^"]*)"/.exec(users)?.[1] ?? "" });
    }
  }
  return { terminals, listeners, procs };
}

// a listener belongs to the terminal it descends from, else the one whose id and socket its environment carries
export function sessionPorts(listing, terminals) {
  const byPid = new Map(terminals.filter((t) => t.pid).map((t) => [t.pid, t.address]));
  const byEnv = new Map();
  for (const t of listing.terminals) {
    if (t.id && t.socket && byPid.has(t.pid)) byEnv.set(`${t.id}|${t.socket}`, byPid.get(t.pid));
  }
  const rows = new Map();
  for (const l of listing.listeners) {
    const proc = listing.procs.get(l.pid);
    const owner = proc?.chain.map((p) => byPid.get(p)).find(Boolean) ?? (proc?.id ? byEnv.get(`${proc.id}|${proc.socket}`) : null);
    if (!owner) continue;
    const key = `${owner}:${l.port}`;
    const reach = reachOf(l.host);
    const row = rows.get(key);
    if (!row) rows.set(key, { port: l.port, name: l.name, pid: l.pid, terminal: owner, reach });
    else if (row.reach !== reach) row.reach = row.reach === "any" || reach === "any" ? "any" : row.reach === "loopback" || reach === "loopback" ? "loopback" : row.reach;
  }
  const order = new Map(terminals.map((t, i) => [t.address, i]));
  return [...rows.values()].sort((a, b) => (order.get(a.terminal) - order.get(b.terminal)) || a.port - b.port);
}

// what to open or copy for a port on this computer
export function hostFor(reach) {
  if (reach === "any" || reach === "loopback") return "localhost";
  return reach.includes(":") ? `[${reach}]` : reach;
}

// a plain host:port is a host name to ssh, so a port goes in as ssh://
export function sshTarget(target) {
  const m = /^(.*):(\d+)$/.exec(target);
  if (target.startsWith("ssh://") || !m) return target;
  const host = m[1].includes("@") ? m[1].slice(m[1].indexOf("@") + 1) : m[1];
  if (!host || host.includes(":") || host.includes("[")) return target;
  return `ssh://${target}`;
}

// machine: one entry of `machine ls --json`. network machines have no ssh, ssh machines are not on the network
export function forwardCommand(machine, local, remote, core) {
  const ok = (n) => Number.isInteger(n) && n >= 1 && n <= 65535;
  if (!ok(local) || !ok(remote)) return { error: "That is not a port number" };
  if (!machine?.name) return { error: "This machine is not in the machine list" };
  const target = String(machine.target ?? "");
  if (machine.via) return { error: `${machine.name} is reached with a custom command, which cannot forward ports` };
  if (machine.network || target.startsWith("net:")) {
    return { method: "network", argv: [core, "forward", machine.name, `${local}:${remote}`] };
  }
  if (!target || target.startsWith("-") || /\s/.test(target)) return { error: `${machine.name} has no ssh address` };
  return {
    method: "ssh",
    argv: ["ssh", "-N", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30",
      "-L", `127.0.0.1:${local}:localhost:${remote}`, "--", sshTarget(target)],
  };
}

// the remote port's own number when it is free here and unprivileged, else the next free one
export function pickLocalPort(remote, taken) {
  let p = remote < 1024 ? remote + 8000 : remote;
  for (let i = 0; i < 200 && p <= 65535; i += 1, p += 1) if (!taken.has(p)) return p;
  return null;
}

export function parseStatus(stdout) {
  const out = new Map();
  for (const line of String(stdout ?? "").split("\n")) {
    if (!line) continue;
    const [pid, start, up, ...rest] = line.split("|");
    out.set(Number(pid), { start: start ?? "", listening: up === "1", line: rest.join("|").trim() });
  }
  return out;
}

const TIMEOUT = 20000;

// stop lists forwards still connecting after the timeout
export function reconcile(records, status, now) {
  const stop = [];
  const next = records.map((r) => {
    if (r.state === "ended") return r;
    const s = status.get(r.pid);
    if (!s) return r;
    const alive = Boolean(s.start) && (!r.start || s.start === r.start);
    if (!alive) return { ...r, state: "ended", error: r.state === "starting" ? (s.line || "The forward ended before it connected") : (r.error ?? null) };
    const start = r.start || s.start;
    if (s.listening) return { ...r, start, state: "active", error: null };
    if (r.state === "starting" && now - r.at > TIMEOUT) {
      stop.push({ ...r, start });
      return { ...r, start, state: "ended", error: `Timed out connecting to ${r.machine}` };
    }
    return { ...r, start };
  });
  return { next, stop };
}

// args: none. prints the core the app runs: the first in HERDR_CORE_DIRS, else the one on PATH
export const CORE = `
IFS=:
for d in \${HERDR_CORE_DIRS:-}; do for n in herdr-core hc; do [ -x "$d/$n" ] && { echo "$d/$n"; exit 0; }; done; done
command -v hc || command -v herdr-core
`;

// args: none. prints what listens on this computer in the columns of ss
export const TAKEN = `
[ "$(uname -s)" = Darwin ] || exec ss -ltnH
PATH=$PATH:/usr/sbin
netstat -anp tcp | awk '$NF == "LISTEN" { a = $4; sub(/[.][0-9]+$/, "", a); print "LISTEN 0 0 " a ":" substr($4, length(a) + 2) }'
`;

export function takenPorts(ssOutput) {
  const taken = new Set();
  for (const line of String(ssOutput ?? "").split("\n")) {
    const at = splitAddress(line.trim().split(/\s+/)[3] ?? "");
    if (at) taken.add(at.port);
  }
  return taken;
}

export function lastLine(text) {
  return String(text ?? "").trim().split("\n").pop().trim();
}
