# temporary: compares dactyl-core builds in one job. args: what label=path[,ENV=value...] ...
import os, pty, random, re, shutil, signal, statistics as st, subprocess, sys, tempfile, time
signal.signal(signal.SIGTERM, lambda *a: sys.exit(9))
what = sys.argv[1]
B = {}
for a in sys.argv[2:]:
    label, rest = a.split("=", 1)
    path, *env = rest.split(",")
    B[label] = (path, dict(e.split("=", 1) for e in env))
R = os.path.realpath(tempfile.mkdtemp(prefix="mm", dir="/var/tmp"))
med = lambda v: st.median(v)

def mk(label, i):
    h = f"{R}/{i}"
    for d in "hrsb": os.makedirs(f"{h}/{d}", mode=0o700)
    shutil.copy(B[label][0], h + "/b/dactyl-core")
    e = {"HOME": h+"/h", "XDG_RUNTIME_DIR": h+"/r", "XDG_STATE_HOME": h+"/s", "DC_SESSION": "m", "PATH": h+"/b:/usr/bin:/bin", "SHELL": "/bin/sh", "TERM": "xterm-256color", "LANG": "C.UTF-8", **B[label][1]}
    return h + "/b/dactyl-core", e
def dc(s, *a, check=True):
    g = subprocess.run([s[0], *a], env=s[1], capture_output=True, text=True, errors="replace", timeout=120)
    if check and g.returncode: raise RuntimeError(f"{a}: {g.stderr}{g.stdout}")
    return g.stdout
def procs(s):
    d = os.path.dirname(s[0])
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                if os.readlink(f"/proc/{p}/exe").startswith(d): yield int(p)
            except OSError: pass
def stats(s):
    u = k = f = 0
    for p in procs(s):
        x = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()
        f += int(x[7]); u += int(x[11]); k += int(x[12])
    return u*10, k*10, f
def role(p):
    c = open(f"/proc/{p}/cmdline").read().split("\0")
    return "holder" if any("hold" in a for a in c[1:]) else "server"
def stop(s):
    subprocess.run([s[0], "server", "stop"], env=s[1], capture_output=True)
    time.sleep(.5)
    for p in list(procs(s)): os.kill(p, signal.SIGKILL)

def loads(big, small):
    log = b"".join(b"2026-12-25 04:%02d:%02d \x1b[32mINFO\x1b[0m worker-%d handled request id=%08x in %d ms status=200\r\n" % (i//60%60, i%60, i%8, i*2654435761 % 2**32, i % 900) for i in range(20000))
    q = random.Random(6); out = []
    for f in range(200):
        out.append(b"\x1b[?2026h\x1b[H")
        for y in range(30):
            out.append(b"\x1b[%d;1H" % (y+1))
            for x in range(10): out.append(b"\x1b[38;2;%d;%d;%dm%s" % (q.randrange(256), q.randrange(256), q.randrange(256), bytes(q.choices(b"abcdefgh ", k=9))))
        out.append(b"\x1b[0m\x1b[?2026l")
    one = b"".join(out)
    open(R+"/log", "wb").write((log*(big//len(log)+1))[:big])
    open(R+"/tui", "wb").write((one*(small//len(one)+1))[:small])
    open(R+"/lf", "wb").write((log.replace(b"\r\n", b"\n")*(small//len(log)+2))[:small])
    return {"log raw": (f"stty raw -echo; cat {R}/log", big), "full-screen raw": (f"stty raw -echo; cat {R}/tui", small),
            "log normal": (f"cat {R}/lf", small), "17-byte lines normal": (f"yes 0123456789abcdef | head -c {small}", small)}
def play(s, name, cmd):
    done = f"{R}/done"
    a = stats(s); t = time.monotonic()
    dc(s, "run", "--bg", "--no-parent", "--name", name, "--", "sh", "-c", f"{cmd}; : > {done}")
    while not os.path.exists(done): time.sleep(.002)
    w = time.monotonic() - t; time.sleep(.3)
    b = stats(s); os.unlink(done)
    return (w, *(y - x for x, y in zip(a, b)))

def rate():
    rounds = int(os.environ.get("ROUNDS", 6)); L = loads(150_000_000, 60_000_000)
    S = {k: mk(k, f"r{i}") for i, k in enumerate(B)}; res = {}
    try:
        for s in S.values(): dc(s, "server", "start")
        for r in range(rounds):
            for l, (c, n) in L.items():
                ks = list(S); ks = ks[r % len(ks):] + ks[:r % len(ks)]
                if r % 2: ks.reverse()
                for k in ks: res.setdefault((l, k), []).append(play(S[k], f"x{r}{len(res)}{k}".replace(" ", ""), c))
        base = list(S)[0]
        print(f"{'load':22}{'build':14}{'MB/s':>8}{'vs first':>9}{'cpu ms/MB':>11}{'vs first':>9}{'user':>7}{'sys':>7}{'faults/MB':>11}   MB/s each round")
        for l, (c, n) in L.items():
            m = n/1e6; sp = lambda k: med([m/x[0] for x in res[l, k]]); cp = lambda k: med([(x[1]+x[2])/m for x in res[l, k]])
            for k in S:
                v = res[l, k]
                print(f"{l:22}{k:14}{sp(k):8.1f}{100*(sp(k)/sp(base)-1):+8.1f}%{cp(k):11.2f}{100*(cp(k)/cp(base)-1):+8.1f}%{med([x[1]/m for x in v]):7.2f}{med([x[2]/m for x in v]):7.2f}{med([x[3]/m for x in v]):11.1f}   {' '.join(f'{m/x[0]:.0f}' for x in v)}")
    finally:
        for s in S.values(): stop(s)

def usage(s, tag, label):
    for p in sorted(procs(s)):
        x = open(f"/proc/{p}/smaps_rollup").read()
        g = lambda k: int(re.search(k + r":\s+(\d+)", x)[1]) / 1024
        print(f"{label:14}{tag:28}{role(p):8} rss {g('Rss'):7.1f}  anon {g('Anonymous'):7.1f}  threads {len(os.listdir(f'/proc/{p}/task'))}", flush=True)
def mem():
    rounds = int(os.environ.get("MEM_ROUNDS", 4))
    for i, k in enumerate(B):
        s = mk(k, f"m{i}")
        try:
            dc(s, "server", "start"); time.sleep(1)
            dc(s, "run", "--bg", "--no-parent", "--name", "keep", "--", "sh", "-c", "sleep 100000"); time.sleep(2); usage(s, "idle, 1 terminal", k)
            for t in range(50): dc(s, "run", "--bg", "--no-parent", "--name", f"i{t}", "--", "sh", "-c", "echo hi; sleep 100000")
            time.sleep(3); usage(s, "50 idle terminals", k)
            for t in range(50): dc(s, "kill", f"i{t}"); dc(s, "rm", f"i{t}", check=False)
            time.sleep(3); usage(s, "50 idle closed", k)
            for r in range(rounds):
                for t in range(10): dc(s, "run", "--bg", "--no-parent", "--name", f"n{r}x{t}", "--", "sh", "-c", "seq 1 200000; sleep 100000")
                time.sleep(6)
                if r in (0, rounds-1): usage(s, f"round {r} open", k)
                for t in range(10): dc(s, "kill", f"n{r}x{t}"); dc(s, "rm", f"n{r}x{t}", check=False)
                time.sleep(3); usage(s, f"round {r} closed", k)
            time.sleep(15); usage(s, "15 s later", k)
        finally: stop(s)

def start():
    S = {k: mk(k, f"c{i}") for i, k in enumerate(B)}; res = {}
    try:
        for s in S.values(): dc(s, "server", "start"); dc(s, "run", "--bg", "--no-parent", "--name", "keep", "--", "sleep", "100000")
        for r in range(200):
            for k, s in S.items():
                for a in ("--version", "ls"):
                    t = time.perf_counter(); subprocess.run([s[0], a], env=s[1], stdout=subprocess.DEVNULL, check=True)
                    res.setdefault((a, k), []).append((time.perf_counter()-t)*1000)
        for (a, k), v in sorted(res.items()): print(f"dcore {a:10}{k:14} median {med(v):6.2f} ms  p10 {sorted(v)[20]:6.2f}")
    finally:
        for s in S.values(): stop(s)
    for k, (p, _) in B.items(): print(f"size {k:14} {os.path.getsize(p)/1e6:.2f} MB")

def prof():
    L = loads(400_000_000, 100_000_000)
    for i, k in enumerate(B):
        s = mk(k, f"p{i}")
        try:
            dc(s, "server", "start"); dc(s, "run", "--bg", "--no-parent", "--name", "keep", "--", "sleep", "100000"); time.sleep(1)
            for l in ("log raw", "full-screen raw"):
                for r in ("server", "holder"):
                    pid = [p for p in procs(s) if role(p) == r][0]
                    d = f"{R}/perf{i}{r}"
                    pf = subprocess.Popen(["sudo", "perf", "record", "-q", "-e", "cpu-clock", "-F", "1999", "-g", "-p", str(pid), "-o", d], stderr=subprocess.DEVNULL)
                    time.sleep(1); play(s, f"p{l[:3]}{r}", L[l][0]); subprocess.run(["sudo", "pkill", "-INT", "-x", "perf"]); pf.wait()
                    print(f"\n#### {k}: {l}: {r}", flush=True)
                    for mode in (["--no-children", "-g", "none"],):
                        o = subprocess.run(["sudo", "perf", "report", "-i", d, "--stdio", "--sort", "symbol", "--percent-limit", "0.7", *mode], capture_output=True, text=True).stdout
                        print("\n".join(x for x in o.splitlines() if x.strip() and not x.startswith("#"))[:6000], flush=True)
            for r in ("server", "holder"):
                pid = [p for p in procs(s) if role(p) == r][0]
                sc = subprocess.Popen(["sudo", "strace", "-f", "-c", "-p", str(pid), "-o", f"{R}/sc"], stderr=subprocess.DEVNULL)
                time.sleep(1); play(s, f"s{r}", f"stty raw -echo; head -c 40000000 {R}/log"); subprocess.run(["sudo", "pkill", "-INT", "-x", "strace"]); sc.wait()
                print(f"\n#### {k}: syscalls for 40 MB log raw: {r}"); print("\n".join(open(f"{R}/sc").read().splitlines()[:14]), flush=True)
        finally: stop(s)
try: {"rate": rate, "mem": mem, "start": start, "prof": prof}[what]()
finally: subprocess.run(["sudo", "rm", "-rf", R])
