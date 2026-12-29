#!/usr/bin/env python3
"""escapes are refused and runaway scripts are ended. run by smoke.sh, which sets up the throwaway server"""
import json, os, pty, shutil, signal, subprocess, sys, time

from harness import MAC, check, finish, until, ended, pids, program

HERE = os.path.dirname(os.path.abspath(__file__))
LUA = os.path.join(HERE, "..", "dactyl-lua")
BLOCK = os.path.join(HERE, "..", "dactyl-block")
if os.environ.get("DC_SESSION") != "rexlua" or os.environ["XDG_RUNTIME_DIR"].startswith("/run/"):
    sys.exit("run this through smoke.sh")

WORK = os.path.abspath("sandbox")
os.makedirs(WORK)
os.chdir(WORK)


def write(name, text, mode="w"):
    with open(name, mode) as f:
        f.write(text)
    return os.path.abspath(name)


def script(name, code, env=None, **kw):
    write(name, code)
    started = time.monotonic()
    p = subprocess.run([LUA, "do", "./" + name], capture_output=True, text=True, timeout=40,
                       env=dict(os.environ, **(env or {})), stdin=subprocess.DEVNULL, **kw)
    p.seconds = time.monotonic() - started
    return p


def result(p):
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"error": p.stdout + p.stderr}


def lua_left():
    found = []
    for pid in pids():
        try:
            argv, env = program(pid)
            if argv and argv[-1].endswith("rex.lua") and env.get("XDG_RUNTIME_DIR") == os.environ["XDG_RUNTIME_DIR"]:
                found.append(pid)
        except OSError:
            pass
    return found


def gone(path, seconds=5):
    """whether the process whose pid is in this file has ended"""
    if MAC and path == "pid":
        # lua has no /proc there to read its own pid from
        return until(lambda: not lua_left(), seconds)
    with open(path) as f:
        pid = int(f.read().split()[0])
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ended(pid):
            return True
        time.sleep(0.05)
    os.kill(pid, signal.SIGKILL)
    return False


# writes the interpreter's pid, so a test can see that it ended. on macos the file only says that the script runs
PID = 'do local out = io.open("pid", "w") out:write("up") out:close() end\n' if MAC else 'do local f = io.open("/proc/self/stat") local s = f:read("*a") f:close() local out = io.open("pid", "w") out:write(s) out:close() end\n'

ESCAPES = r'''
local out = {}
local function refused(name, fn)
  local ok, a, b = pcall(fn)
  local said = tostring((not ok and a) or b)
  out[name] = (not ok or a == nil) and (said:find("dactyl lua", 1, true) or said:find("use rex.exec", 1, true)) and true or said
end
refused("execute", function() return os.execute("true") end)
refused("popen", function() return io.popen("true") end)
refused("loadlib", function() return package.loadlib("libc.so.6", "system") end)
refused("registry", function() return debug.getregistry() end)
-- what debug finds in a loader, and in what it finds there
local function reaches(fn, seen)
  for i = 1, 60 do
    local name, value = debug.getupvalue(fn, i)
    if not name then break end
    if type(value) == "function" and not seen[value] then
      seen[value] = true
      local ok, chunk = pcall(value, string.dump(function() return 1 end))
      if ok and type(chunk) == "function" or reaches(value, seen) then return true end
    end
  end
  return false
end
for _, name in ipairs({ "load", "loadstring", "loadfile", "dofile" }) do
  if _G[name] then out["upvalues of " .. name] = not reaches(_G[name], {}) end
end
for i, fn in ipairs(package.searchers or package.loaders) do out["upvalues of searcher " .. i] = not reaches(fn, {}) end
out["upvalues of getupvalue"] = not reaches(debug.getupvalue, {})
out.setupvalue = debug.setupvalue(load, 1, print) == nil
local kept = 5
local function mine() return kept end
out["a script's own upvalues"] = select(2, debug.getupvalue(mine, 1)) == 5 and debug.setupvalue(mine, 1, 6) == "kept" and mine() == 6
if debug.upvaluejoin then
  debug.upvaluejoin(mine, 1, load, 1)
  out.upvaluejoin = mine() == 6
end
local code = string.dump(function() return 1 end)
local load_text = loadstring or load
refused("loadstring", function() return load_text(code) end)
refused("load", function() return load(function() local c = code code = nil return c end) end)
code = string.dump(function() return 1 end)
local function save(path, ...) local f = io.open(path, "wb") f:write(...) f:close() end
save("byte.lua", code)
save("hash.lua", "#\n", code)
refused("loadfile", function() return loadfile("byte.lua") end)
refused("hash", function() return loadfile("hash.lua") end)
refused("dofile", function() return dofile("byte.lua") end)
package.path = "./?.lua;" .. package.path
local ok, err = pcall(require, "byte")
out.require_bytecode = not ok and tostring(err):find("precompiled", 1, true) ~= nil or tostring(err)
package.cpath = "/usr/lib/lua/5.1/?.so;/usr/lib/x86_64-linux-gnu/lua/5.1/?.so"
ok = pcall(require, "lpeg")
out.c_module = not ok and #(package.searchers or package.loaders) == 2
if jit then
  refused("ffi", function() return require("ffi") end)
  refused("buffer", function() return require("string.buffer") end)
  refused("util", function() return require("jit.util") end)
  local literal = load_text("return 1LL")()
  out.literal = type(package.loaded.ffi) ~= "table" and not pcall(require, "ffi")
end
save("mod.lua", "local name = ... return { name = name }")
save("plain.lua", "#!/usr/bin/env lua\nreturn 7")
out.works = require("mod").name == "mod" and dofile("plain.lua") == 7 and loadfile("plain.lua")() == 7
  and load_text("return 3")() == 3 and debug.traceback ~= nil and os.getenv("HOME") ~= nil
local parts = { "return ", "4" }
out.reader = load(function() return table.remove(parts, 1) end)() == 4
return out
'''

for interpreter in ("luajit", "lua5.1", "lua"):
    if not shutil.which(interpreter):
        continue
    p = script("escapes.lua", ESCAPES, {"DACTYL_LUA_BIN": shutil.which(interpreter)})
    found = result(p)
    wrong = {k: v for k, v in found.items() if v is not True}
    check("escapes are refused on " + interpreter, p.returncode == 0 and len(found) >= 13 and not wrong, wrong or p.stderr)

p = script("native.lua", 'return { loadlib = type(package.loadlib("%s", "system")) }' % ("/usr/lib/libSystem.B.dylib" if MAC else "libc.so.6"), {"DACTYL_LUA_NATIVE": "1"})
check("native=1 allows loading native code", result(p).get("loadlib") == "function", p.stderr)

ENV = 'return { token = os.getenv("GH_TOKEN"), key = os.getenv("ANTHROPIC_API_KEY"), agent = os.getenv("SSH_AUTH_SOCK"), plain = os.getenv("PLAIN") }'
secrets = {"GH_TOKEN": "t", "ANTHROPIC_API_KEY": "k", "SSH_AUTH_SOCK": "/x", "PLAIN": "p"}
p = script("env.lua", ENV, secrets)
check("the environment is passed through by default", result(p).get("token") == "t", p.stdout + p.stderr)
p = script("env.lua", ENV, dict(secrets, DACTYL_LUA_CLEAN_ENV="1"))
check("clean_env=1: secrets are not in the interpreter's environment", result(p) == {"plain": "p"}, p.stdout + p.stderr)
check("asking for a removed variable says why", "GH_TOKEN is kept from scripts" in p.stderr, p.stderr)
p = script("env.lua", ENV, dict(secrets, DACTYL_LUA_CLEAN_ENV="0"))
check("clean_env=0 keeps them", result(p).get("token") == "t", p.stdout + p.stderr)

PROCESS = r'''
local function read(p) local f = io.open(p) if not f then return nil end local s = f:read("*a") f:close() return s end
local fds = {}
for n = 0, 200 do if read("/proc/self/fdinfo/" .. n) then fds[#fds + 1] = n end end
local stat = read("/proc/self/stat")
local pid, group = stat:match("^(%d+) %b() %S %d+ (%d+)")
return { fds = #fds, extra = read("/proc/self/fdinfo/77") ~= nil, group = pid == group,
  status = read("/proc/self/status"), limits = read("/proc/self/limits") }
'''
spare = os.open("/dev/null", os.O_RDONLY)
os.dup2(spare, 77)
p = script("process.lua", PROCESS, pass_fds=(77,))
found = result(p)
limits = found.get("limits", "")


def limit(name):
    return next((line[26:].split()[0] for line in limits.splitlines() if line.startswith(name)), None)


if not MAC:
    # 0, 1, 2, the two pipes, and rex.lua's own open of each of them
    check("no descriptor but stdio and the two pipes", found.get("extra") is False and found.get("fds") <= 7, found.get("fds"))
    check("no_new_privs", "NoNewPrivs:\t1" in found.get("status", ""), found.get("status"))
    check("its own process group", found.get("group") is True)
    check("memory limit", limit("Max data size") == str(1024 << 20), limits)
    check("file size limit", limit("Max file size") == str(4096 << 20), limits)
    check("no forking", limit("Max processes") == "0", limits)

if not MAC and shutil.which("luajit") and os.getuid():
    p = script("fork.lua", '''local ffi = require("ffi") ffi.cdef("int fork(void); void _exit(int);")
local pid = ffi.C.fork() if pid == 0 then ffi.C._exit(0) end return pid''',
               {"DACTYL_LUA_NATIVE": "1", "DACTYL_LUA_BIN": shutil.which("luajit")})
    check("a fork from native code fails", p.stdout.strip() == "-1", p.stdout + p.stderr)

short = {"DACTYL_LUA_CPU_SECONDS": "2"}
for name, code in (("loop.lua", "while true do end"), ("timer.lua", "rex.after(0.1, function() while true do end end)")):
    p = script(name, PID + code, short)
    check("endless loop in %s is ended by name" % name,
          p.returncode == 1 and name + " was ended: it ran for 2 seconds of cpu time" in p.stderr and p.seconds < 15,
          (p.returncode, p.stderr, p.seconds))
    check("no interpreter is left after " + name, gone("pid"))
p = script("sleeper.lua", "local n = 0 local t t = rex.every(0.5, function() n = n + 1 if n == 8 then t:cancel() print('slept') end end)", short)
check("a script that mostly sleeps is not ended", p.returncode == 0 and "slept" in p.stdout, p.stderr)

# macos holds a process to no memory limit
if not MAC:
    p = script("hog.lua", PID + 'local t = {} for i = 1, 1e9 do t[i] = string.rep("x", 1e6) .. i end',
               {"DACTYL_LUA_MEMORY_MB": "200"})
    check("memory growth is stopped", p.returncode != 0 and "not enough memory" in p.stderr, (p.returncode, p.stderr))
    check("no interpreter is left after memory", gone("pid"))

p = script("big.lua", PID + 'local f = io.open("big", "w") for i = 1, 100 do f:write(string.rep("x", 1e5)) f:flush() end',
           {"DACTYL_LUA_FILE_MB": "1"})
check("a large file is stopped", p.returncode == 1 and "big.lua was ended: it wrote a file past 1 MB" in p.stderr
      and os.path.getsize("big") <= 1 << 20, (p.returncode, p.stderr))
check("no interpreter is left after a large file", gone("pid"))

p = script("flood.lua", PID + 'while true do rex.fs.stat("/") end', {"DACTYL_LUA_CALLS": "2000"})
check("a flood of calls is ended by name", p.returncode == 1 and "flood.lua was ended: it made more than 2000 calls" in p.stderr, p.stderr)
check("no interpreter is left after a flood", gone("pid"))

p = script("opens.lua", PID + '''for i = 1, 50 do
  rex.session.new_window{ window_label = "o", layout = rex.layout.block{ flavor = "shell", options = { command = { "true" } } } }
end''', {"DACTYL_LUA_OPENS": "3"})
check("opening terminals in a loop is ended", p.returncode == 1 and "it asked for more than 3 terminals" in p.stderr, p.stderr)
LAYOUT = PID + '''local function pane() return rex.layout.block{ flavor = "shell", options = { command = { "sleep", "30" } } } end
local layout = pane()
for i = 2, %d do layout = { split = { direction = "vertical", before = layout, after = pane() } } end
local before = #rex.call("terminal.list", {}).terminals
print(before) io.stdout:flush()
local made = rex.session.new_window{ window_label = "o", layout = layout }
print(#rex.call("terminal.list", {}).terminals - before)
for _, id in ipairs(made.block_ids) do rex.call("block.close", { block_id = id }) end'''
count = 'return #rex.call("terminal.list", {}).terminals'
p = script("layout.lua", LAYOUT % 10, {"DACTYL_LUA_OPENS": "3"})
left = script("count.lua", count).stdout.strip()
check("every block of a layout counts, before any opens", p.returncode == 1 and "it asked for more than 3 terminals" in p.stderr
      and p.stdout.split() == [left], (p.stdout, p.stderr, left))
p = script("layout.lua", LAYOUT % 3, {"DACTYL_LUA_OPENS": "3"})
check("a layout as large as the limit opens", p.returncode == 0 and p.stdout.split()[1:] == ["3"], (p.stdout, p.stderr))

p = script("many.lua", '''local out = {}
for i = 1, 4 do local h, err = rex.exec.start{ "sleep", "20" } out[i] = h and "ran" or err end
return out''', {"DACTYL_LUA_PROCESSES": "3"})
found = result(p)
check("running commands are capped", isinstance(found, list) and found[:3] == ["ran"] * 3 and "3 commands" in found[3], found)

p = script("tree.lua", '''rex.exec.start{ "sh", "-c", "sleep 30 & echo $! > child; wait" }
while not io.open("child") or io.open("child"):read("*a") == "" do rex.sleep(0.05) end''')
check("what a command started ends with the script", p.returncode == 0 and gone("child"), p.stderr)

p = script("left.lua", '''local h = rex.exec.start{ "sh", "-c", "sleep 30 & echo $! > child2" }
while h:running() do rex.sleep(0.05) end''')
check("and what a finished command left behind", p.returncode == 0 and gone("child2"), p.stderr)

p = script("daemon.lua", '''local h = rex.exec.start{ "sh", "-c", "setsid sleep 30 & echo $! > child3; sleep 0.3" }
while h:running() do rex.sleep(0.05) end''')
with open("child3") as f:
    daemon = int(f.read())
time.sleep(0.3)
check("but not a daemon", p.returncode == 0 and not ended(daemon), p.stderr)
os.kill(daemon, signal.SIGTERM)

for name, code, said in (("exits first", "sleep 20 & echo $! > late; echo hi", "hi\n"),
                         ("is ended", "sleep 20; echo hi", ""),
                         ("exits first and leaves a daemon", "setsid sleep 6 & echo hi", "hi\n"),
                         ("leaves one that ignores SIGTERM", "trap '' TERM; sleep 20 & echo hi", "hi\n")):
    p = script("late.lua", 'return rex.exec({ "sh", "-c", rex.args.code }, { timeout = 1 })'.replace("rex.args.code", json.dumps(code)))
    found = result(p)
    check("a timeout holds when the command " + name, found.get("timed_out") is True and found.get("ok") is False
          and found.get("stdout") == said and p.seconds < 5.5, (found, p.seconds))
check("and ends what it left", gone("late"))
p = script("slow.lua", '''local h = rex.exec.start({ "sh", "-c", "echo hi" }, { timeout = 1 })
local stop = os.time() + 3
while os.time() < stop do end
return h:wait()''')
found = result(p)
check("a command that ended in time is not timed out by a slow script", found.get("timed_out") is False
      and found.get("ok") is True and found.get("stdout") == "hi\n", (found, p.stderr))

p = script("fair.lua", '''local ticks, heard = 0, false
local t t = rex.every(0.000001, function() ticks = ticks + 1 end)
rex.on("block_created", function() heard = true end)
rex.after(0.1, function() rex.call("terminal.run", { argv = { "true" }, no_parent = true, rm = true }) end)
local stop = os.time() + 4
local again
again = function()
  if heard or os.time() > stop then print(heard, ticks > 1) rex.stop(0) else rex.after(0, again) end
end
rex.after(0, again)''')
check("a timer that is always due does not keep events out", p.stdout.split() == ["true", "true"], (p.stdout, p.stderr))

write("orphan.lua", PID + "while true do end")
os.remove("pid")
host = subprocess.Popen([LUA, "do", "./orphan.lua"], stdin=subprocess.DEVNULL)
end = time.monotonic() + 8
while not (os.path.exists("pid") and os.path.getsize("pid")) and time.monotonic() < end:
    time.sleep(0.05)
check("a script in a loop has started", os.path.exists("pid") and os.path.getsize("pid") > 0)
host.kill()
host.wait()
if MAC:
    # nothing there ends a child with its parent, so one in a loop stays
    left = lua_left()
    print("skip the interpreter dies with a killed host: %d left" % len(left))
    for pid in left:
        os.kill(pid, signal.SIGKILL)
else:
    check("the interpreter dies with a killed host", gone("pid"))

if not MAC:
    # the cgroup, with a stand-in systemd-run that records how it was called
    os.makedirs("fake/run/systemd")
    os.makedirs("fake/bin")
    write("fake/run/systemd/private", "")
    write("fake/bin/systemd-run", '''#!/bin/sh
echo "$*" >> "$FAKE_LOG"
[ -z "$FAKE_FAIL" ] || { echo "Failed to connect to bus" >&2; exit 1; }
while [ "$1" != -- ]; do shift; done
shift
exec "$@"
''')
    os.chmod("fake/bin/systemd-run", 0o755)
    write("check.lua", "")
    fake = {"XDG_RUNTIME_DIR": os.path.abspath("fake/run"), "PATH": os.path.abspath("fake/bin") + ":" + os.environ["PATH"],
            "FAKE_LOG": os.path.abspath("fake/log")}


    def with_fake(extra, keep=False):
        write("fake/log", "")
        if not keep and os.path.exists("fake/run/dactyl-lua.scope"):
            os.remove("fake/run/dactyl-lua.scope")
        p = subprocess.run([LUA, "config", "check", os.path.abspath("check.lua")], capture_output=True, text=True, timeout=30,
                           env=dict(os.environ, **fake, **extra))
        with open("fake/log") as f:
            return p, f.read().splitlines()


    p, calls = with_fake({})
    want = "--user --scope --quiet --collect -p MemoryMax=1024M -p MemorySwapMax=0 -p TasksMax=16 -- "
    check("runs in a scope with limits", p.returncode == 0 and len(calls) == 2 and calls[0] == want + "true"
          and calls[1].startswith(want) and calls[1].endswith("rex.lua"), (p.stderr, calls))
    p, calls = with_fake({}, keep=True)
    check("a yes is remembered", p.returncode == 0 and len(calls) == 1 and calls[0].endswith("rex.lua"), (p.stderr, calls))
    p, calls = with_fake({"DACTYL_LUA_MEMORY_MB": "300", "DACTYL_LUA_TASKS": "0", "DACTYL_LUA_CPU_PERCENT": "50"}, keep=True)
    check("limits change the scope", len(calls) == 2 and "MemoryMax=300M" in calls[-1] and "Tasks" not in calls[-1]
          and "CPUQuota=50%" in calls[-1], calls)
    p, calls = with_fake({"FAKE_FAIL": "1"})
    check("a failing systemd-run is passed over quietly", p.returncode == 0 and "exists: yes" in p.stdout and p.stderr == ""
          and len(calls) == 1, (p.returncode, p.stdout, p.stderr, calls))
    p, calls = with_fake({"DACTYL_LUA_CGROUP": "0"})
    check("cgroup=0 does not call it", p.returncode == 0 and calls == [], calls)

    conf = os.path.join(os.environ["XDG_CONFIG_HOME"], "dactyl", "lua.conf")
    os.makedirs(os.path.dirname(conf), exist_ok=True)
    write(conf, "# test\nmemory_mb = 512\nfile_mb = off\nnonsense = 1\n")
    p = script("process.lua", PROCESS)
    limits = result(p).get("limits", "")
    check("lua.conf changes a limit", limit("Max data size") == str(512 << 20) and limit("Max file size") == "unlimited", limits)
    check("lua.conf says what it ignores", "ignoring nonsense = 1" in p.stderr, p.stderr)
    p = script("process.lua", PROCESS, {"DACTYL_LUA_MEMORY_MB": "256"})
    limits = result(p).get("limits", "")
    check("the environment wins over lua.conf", limit("Max data size") == str(256 << 20), limits)
    write(conf, "sandbox = off\n")
    p = script("process.lua", PROCESS)
    found = result(p)
    limits = found.get("limits", "")
    check("sandbox=off removes it all", "NoNewPrivs:\t0" in found.get("status", "") and limit("Max processes") != "0"
          and found.get("group") is False, found.get("status"))
    os.remove(conf)

# a block that never comes back from a key
write("stuck.lua", '''rex.block_type{ name = "test.stuck", init = function() end,
  on_key = function(self, key) while true do end end,
  draw = function() return rex.tui.text("ready") end }''')
pid, fd = pty.fork()
if pid == 0:
    os.environ["DACTYL_LUA_CPU_SECONDS"] = "2"
    os.execv(sys.executable, [sys.executable, "-B", BLOCK, "run", os.path.abspath("stuck.lua"), "--id", "stuck"])
seen, status, pressed = b"", None, False
end = time.monotonic() + 20
while status is None and time.monotonic() < end:
    try:
        seen += os.read(fd, 65536)
    except OSError:
        time.sleep(0.05)
    if not pressed and b"ready" in seen:
        os.write(fd, b"x")
        pressed = True
    done, code = os.waitpid(pid, os.WNOHANG) if b"was ended" in seen else (0, 0)
    if done:
        status = os.waitstatus_to_exitcode(code)
if status is None:
    os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)
check("a stuck block is ended by name", status == 1 and b"stuck.lua was ended" in seen, (status, seen[-400:]))
check("its screen is restored before the message", 0 <= seen.find(b"\x1b[?1049l") < seen.find(b"was ended"), seen[-400:])

finish("sandbox")
