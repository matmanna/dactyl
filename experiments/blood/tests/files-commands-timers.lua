local j = rex.json.encode
print(j(rex.fs.stat(".")))
local r = rex.exec({ "sh", "-c", "cat; echo $FOO $HOME; pwd" }, { cwd = "/tmp", env = { FOO = "bar", HOME = false }, stdin = "in\n" })
print(j(r))
print(j(rex.exec({ "sleep", "30" }, { timeout = 0.5 })))
print(rex.exec{ "/no/such/program" })
print(j(rex.exec({ "sh", "-c", "echo x; echo y >&2" }, { stdout = false })))
print(j(rex.exec({ "env" }, { clear_env = true, env = { ONLY = "1" } })))
local got = {}
local p = assert(rex.exec.start({ "sh", "-c", "read l; echo got:$l; sleep 0.2; echo two" }, { stdin = true, stdout = function(d) got[#got + 1] = d end }))
print(type(p.pid), p:running(), p:write("hello\n"))
print(j(p:wait()), j(got))
local q = assert(rex.exec.start{ "sleep", "30" })
print(q:wait(0.3))
q:kill("SIGINT")
print(j(q:wait()), q:running())
local q2 = assert(rex.exec.start({ "cat" }, { stdin = true }))
q2:write("abc"); q2:close_stdin()
print(q2:wait().stdout)
local d = os.getenv("TMPDIR") .. "/fs1"
print(rex.fs.mkdir(d .. "/a/b"), rex.fs.write(d .. "/a/f.txt", "héllo"), rex.fs.read(d .. "/a/f.txt"), j(rex.fs.list(d .. "/a")))
print(rex.fs.remove(d, { recursive = true }), rex.fs.stat(d))
print(rex.exec.login_path())
local fired = {}
rex.after(0.2, function(c) fired[#fired + 1] = "after:" .. c.origin end)
local n, t2 = 0
t2 = rex.every(0.1, function() n = n + 1; if n == 3 then t2:cancel(); fired[#fired + 1] = "every x3" end end)
rex.after(0.6, function() print(j(fired)) rex.stop(0) end)
