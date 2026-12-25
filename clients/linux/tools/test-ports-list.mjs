// run: node clients/linux/tools/test-ports-list.mjs
// runs the ports list script on real processes with a stand-in ss, with and without grep -z
import { spawn, spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { LIST, parseListing } from "../mods/dactyl-ports/ports.js";

if (process.platform !== "linux") { console.log("skip: needs /proc"); process.exit(0); }

const shell = (process.env.LIST_SH ?? "sh").split(" ");
const path = process.env.LIST_PATH ?? "/usr/local/bin:/usr/bin:/bin";
const dir = mkdtempSync(join(tmpdir(), "list-"));
const tool = (folder, name, text) => {
  mkdirSync(join(dir, folder), { recursive: true });
  writeFileSync(join(dir, folder, name), `#!/bin/sh\n${text}\n`);
  chmodSync(join(dir, folder, name), 0o755);
};
const real = (name) => spawnSync("/bin/sh", ["-c", `command -v ${name}`], { env: { PATH: path }, encoding: "utf8" }).stdout.trim();
tool("ss", "ss", 'cat "$SS_OUT"');
tool("ss", "sed", `echo sed >>"$SED_LOG"; exec ${real("sed")} "$@"`);
tool("noz", "grep", `case "$1" in -*z*) echo "grep: unrecognized option: z" >&2; exit 2;; esac; exec ${real("grep")} "$@"`);
tool("noawk", "awk", "exit 127");
tool("broken", "ss", "echo no netlink; exit 1");

const run = (folders, lines, args) => {
  writeFileSync(join(dir, "out"), lines.join("\n"));
  writeFileSync(join(dir, "seds"), "");
  const r = spawnSync(shell[0], [...shell.slice(1), "-c", LIST, "sh", ...args.map(String)], {
    env: { PATH: [...folders.map((f) => join(dir, f)), path].join(":"), SS_OUT: join(dir, "out"), SED_LOG: join(dir, "seds") },
  });
  const text = r.stdout.toString("latin1");
  const pick = (k) => text.split("\n").filter((l) => l.startsWith(k)).join("\n");
  return {
    code: r.status, err: r.stderr.toString(), listing: parseListing(text),
    all: [pick("T|"), pick("L "), pick("P|")].join("\n"),
    seds: readFileSync(join(dir, "seds"), "utf8").split("\n").length - 1,
  };
};

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };

// each prints its pid and waits on its stdin
const kids = [];
const start = async (script, env = {}) => {
  const kid = spawn("/bin/sh", ["-c", script], { env: { PATH: "/usr/bin:/bin", ...env }, stdio: ["pipe", "pipe", "inherit"] });
  kids.push(kid);
  return { top: kid.pid, pid: Number(String(await new Promise((r) => kid.stdout.once("data", r))).trim()) };
};
const WAIT = "echo $$; read x";
const nest = 'if [ "$1" -gt 0 ]; then n=$(($1 - 1)); sh -c "$0" "$0" "$n"; :; else echo $$; read x; fi';
const nested = (n, env) => start('sh -c "$NEST" "$NEST" "$DEPTH"; :', { NEST: nest, DEPTH: String(n), ...env });
const line = (pid, port) => `LISTEN 0 511 127.0.0.1:${port} 0.0.0.0:* users:(("node",pid=${pid},fd=18))`;

const at = {
  plain: await start(WAIT),
  hc: await start(WAIT, { HC_TERMINAL_ID: "t1", HC_TERMINAL_SOCKET: "/run/a b:c=d" }),
  dc: await start(WAIT, { DC_TERMINAL_ID: "t2", DC_TERMINAL_SOCKET: "/run/two" }),
  near: await start(WAIT, { XHC_TERMINAL_ID: "no", HC_TERMINAL_IDS: "no", HC_TERMINAL: "no" }),
  empty: await start(WAIT, { DC_TERMINAL_ID: "", DC_TERMINAL_SOCKET: "" }),
  lines: await start(WAIT, { A: "x\ny", DC_TERMINAL_ID: "t3\nmore", DC_TERMINAL_SOCKET: "/run/three", Z: "a\n\n" }),
  bytes: await start(`DC_TERMINAL_ID=$(printf 'a\\377\\001b') exec sh -c '${WAIT}'`, { DC_TERMINAL_SOCKET: "/run/\u00e9\\n" }),
  deep: await nested(6, { DC_TERMINAL_ID: "t4", DC_TERMINAL_SOCKET: "/run/four" }),
  deeper: await nested(45),
  named: await start(`printf 'a) S 7 (b' >/proc/$$/comm; ${WAIT}`),
};
const gone = spawnSync("/bin/sh", ["-c", "echo $$"], { encoding: "utf8" }).stdout.trim();
const pids = [...Object.values(at).map((p) => p.pid), 1, Number(gone)];
const lines = [...pids.map((p, i) => line(p, 4000 + i)), line(at.hc.pid, 5000), "LISTEN 0 4096 0.0.0.0:22 0.0.0.0:*"];
const terms = [at.hc.pid, at.deep.top, at.plain.pid, gone];

const fast = run(["ss"], lines, terms);
const slow = run(["noz", "ss"], lines, terms);
const zgrep = spawnSync("/bin/sh", ["-c", "printf 'a\\0b' | grep -qazE '^b'"], { env: { PATH: path } }).status === 0;
check("both ways of reading print the same lines", fast.code === 0 && slow.code === 0 && fast.all === slow.all);
check("a failing awk falls back to the loops", run(["noawk", "ss"], lines, terms).all === slow.all);
if (zgrep) check("the number of processes started does not grow with the listeners", fast.seds === 1 && slow.seds > pids.length);

for (const [name, r] of [["with grep -z", fast], ["without", slow]]) {
  const of = (pid) => r.listing.procs.get(pid) ?? { chain: [] };
  const env = (p, id, socket) => of(p.pid).id === id && of(p.pid).socket === socket;
  check(`${name}: ids and sockets`, env(at.plain, "", "") && env(at.hc, "t1", "/run/a b:c=d") && env(at.dc, "t2", "/run/two") && env(at.near, "", "") && env(at.empty, "", ""));
  check(`${name}: newlines and odd bytes`, env(at.lines, "t3", "/run/three") && env(at.bytes, "a\xff\x01b", "/run/\xc3\xa9\\n"));
  const deep = of(at.deep.pid).chain;
  check(`${name}: a nested listener reaches its terminal`, deep[0] === at.deep.pid && deep.indexOf(at.deep.top) === 7 && deep.includes(process.pid));
  check(`${name}: long chains stop at 40`, of(at.deeper.pid).chain.length === 40);
  check(`${name}: a process name with a bracket`, of(at.named.pid).chain[1] === process.pid);
  check(`${name}: init and a process that ended`, of(1).chain.length === 0 && of(Number(gone)).chain.join() === gone);
  check(`${name}: terminals`, r.listing.terminals.map((t) => t.id).join() === "t1,t4,," && r.listing.listeners.length === pids.length + 1);
}

for (const folders of [["ss"], ["noz", "ss"]]) {
  const none = run(folders, [], []);
  check("no listeners and no terminals", none.code === 0 && none.listing.procs.size === 0 && none.listing.terminals.length === 0);
}
const broken = run(["broken"], [], terms);
check("a failing ss reports its message", broken.code === 1 && broken.err.includes("no netlink"));

for (const k of kids) k.stdin.end();
console.log(bad ? `${bad} failed` : "all passed");
process.exit(bad ? 1 : 0);
