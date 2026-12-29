// run: node clients/linux/tools/test-ports-list.mjs
// runs the ports list script on real processes with a stand-in ss, with and without grep -z
import { spawn, spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { LIST, START, STATUS, STOP, TAKEN, parseListing, parseStatus, sessionPorts, takenPorts } from "../mods/dactyl-ports/ports.js";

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

// macos, with stand-ins that print what its lsof, ps and netstat do
tool("mac", "uname", "echo Darwin");
tool("mac", "lsof", `case "$*" in *-t*) case "$*" in *"-p 300 -iTCP:4000 "*) echo 300;; esac;; *) cat "$LSOF_OUT";; esac`);
tool("mac", "ps", `case "$*" in *lstart*) case "$*" in *300) echo "Mon Dec 28 10:00:00 2026    ";; esac;; *-A*) printf '  1 0\n100 1\n200 100\n300 200\n400 1\n500 1\n';; *) echo "$*" >"$PS_LOG"; cat "$PS_OUT";; esac`);
tool("mac", "netstat", `printf 'Proto Recv-Q Send-Q Local Foreign (state)\ntcp4 0 0 127.0.0.1.4000 *.* LISTEN\ntcp6 0 0 *.5173 *.* LISTEN\ntcp6 0 0 ::1.6000 *.* LISTEN\ntcp4 0 0 10.0.0.2.51000 1.2.3.4.443 ESTABLISHED\n'`);
const mac = (script, args, files = {}) => {
  for (const [name, text] of Object.entries({ LSOF_OUT: "", PS_OUT: "", ...files })) writeFileSync(join(dir, name), text);
  const env = { PATH: `${join(dir, "mac")}:${path}`, LSOF_OUT: join(dir, "LSOF_OUT"), PS_OUT: join(dir, "PS_OUT"), PS_LOG: join(dir, "PS_LOG") };
  const r = spawnSync(shell[0], [...shell.slice(1), "-c", script, "sh", ...args.map(String)], { env, encoding: "utf8" });
  return { code: r.status, out: r.stdout, err: r.stderr };
};
const heard = mac(LIST, [100, 400, 999], {
  LSOF_OUT: "p300\ncnode\nf12\nn127.0.0.1:4000\nf13\nn[::1]:4000\np500\ncGoogle\\x20Chrome\nf7\nn*:5173\n",
  PS_OUT: "  100 /bin/zsh\n  300 node server.js HOME=/h\n  400 bash DC_TERMINAL_ID=t2 DC_TERMINAL_SOCKET=/s/two A=b\n  500 chrome DC_TERMINAL_ID=t2 DC_TERMINAL_SOCKET=/s/two\n",
});
const macList = parseListing(heard.out);
check("macos: every process is asked about at once", readFileSync(join(dir, "PS_LOG"), "utf8").includes("-p 100,400,999,300,500"));
check("macos: terminals, one with a hidden environment and one that ended", heard.code === 0 && macList.terminals.map((t) => `${t.pid}:${t.id}:${t.socket}`).join() === "100:-:,400:t2:/s/two,999::");
check("macos: a name with a space", macList.listeners.at(-1).name === "Google Chrome");
check("macos: ports by descent and by environment", JSON.stringify(sessionPorts(macList, [{ pid: 100, address: "a" }, { pid: 400, address: "b" }]))
  === JSON.stringify([{ port: 4000, name: "node", pid: 300, terminal: "a", reach: "loopback" }, { port: 5173, name: "Google Chrome", pid: 500, terminal: "b", reach: "any" }]));
const spaced = parseListing(mac(LIST, [400, 500], { PS_OUT: "  400 bash DC_TERMINAL_ID=t2 DC_TERMINAL_SOCKET=/my files/one.sock A=b\n  500 bash DC_TERMINAL_ID=t2 DC_TERMINAL_SOCKET=/my files/two.sock\n" }).out);
check("macos: a socket path with a space is read to its end", spaced.terminals.map((t) => t.socket).join() === "/my files/one.sock,/my files/two.sock", spaced.terminals);
check("macos: nothing listens", mac(LIST, []).code === 0);
check("macos: ports in use", [...takenPorts(mac(TAKEN, []).out)].join() === "4000,5173,6000");
const state = parseStatus(mac(STATUS, ["300:4000:/none", "300:4001:/none", "301:4000:/none"]).out);
check("macos: a forward's start time", state.get(300).start === "Mon Dec 28 10:00:00 2026" && state.get(301).start === "");
check("macos: a forward that listens", mac(STATUS, ["300:4000:/none"]).out.includes("2026|1|") && mac(STATUS, ["300:4001:/none"]).out.includes("2026|0|"));

// a forward started, asked about and stopped, with setsid and as macos does without it
for (const [name, folders] of [["with setsid", null], ["without", "bare"]]) {
  if (folders) for (const t of ["sh", "python3", "mkdir", "dirname", "sleep", "uname", "sed", "cut", "tail", "tr", "rm", "grep"]) tool("bare", t, `exec ${real(t)} "$@"`);
  const env = { PATH: folders ? join(dir, folders) : path };
  const sh = (script, ...args) => spawnSync("/bin/sh", ["-c", script, "sh", ...args.map(String)], { env, encoding: "utf8" }).stdout;
  const log = join(dir, "logs", name);
  const pid = Number(sh(START, log, "sleep", "60").trim());
  const now = parseStatus(sh(STATUS, `${pid}:1:${log}`)).get(pid);
  check(`${name}: a forward runs in a session of its own`, pid > 0 && now?.start !== "" && spawnSync("ps", ["-o", "sid=", "-p", pid], { encoding: "utf8" }).stdout.trim() === String(pid));
  sh(STOP, pid, "0", log);
  check(`${name}: another start time stops nothing`, spawnSync("kill", ["-0", String(pid)]).status === 0);
  sh(STOP, pid, now?.start, log);
  await new Promise((done) => setTimeout(done, 200));
  check(`${name}: its own does`, parseStatus(sh(STATUS, `${pid}:1:${log}`)).get(pid).start === "" || spawnSync("ps", ["-o", "stat=", "-p", pid], { encoding: "utf8" }).stdout.startsWith("Z"));
}

for (const k of kids) k.stdin.end();
console.log(bad ? `${bad} failed` : "all passed");
process.exit(bad ? 1 : 0);
