#!/usr/bin/env python3
"""rexlayout on documents alone, with no dactyl-core"""
import os, pty, select, shutil, signal, sys, tempfile, time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import rexlayout  # noqa: E402
from harness import check, finish  # noqa: E402

leaf = {"id": "b1", "type": "block", "content": {"terminal": "t1"}}
doc = {"spaces": [{"id": "s1", "name": "work", "tabs": [{"id": "tb", "name": "one", "root": dict(leaf)}]}]}
block = lambda addr: {"addr": addr, "rec": {}}
session = {"raw": "s1", "label": "work", "blocks": [block("t1"), block("t2")],
           "windows": [{"raw": "tb", "label": "one", "blocks": [block("t1"), block("t2")]}]}
rexlayout.materialize(doc, session)
root = doc["spaces"][0]["tabs"][0]["root"]
check("a lone terminal keeps no children", all("children" not in c for c in root.get("children", []) if "content" in c)
      and "content" not in root, root)
check("both are listed", list(rexlayout.leaves(root)) == ["t1", "t2"], root)
rexlayout.remove(doc, "t2")
tabs = doc["spaces"][0]["tabs"] if doc["spaces"] else []
check("removing the new one keeps the tab", len(tabs) == 1 and list(rexlayout.leaves(tabs[0]["root"])) == ["t1"], doc)
for shell in ("bash", "fish"):
    argv, ok = rexlayout.shell_argv(["ls", "a b"], shell)
    check(shell + " starts a command as a login shell", ok and argv[:2] == [shell, "-l"] and argv[-2:] == ["ls", "a b"], argv)
    check(shell + " is left out again", rexlayout.unwrapped(argv) == ["ls", "a b"], rexlayout.unwrapped(argv))
    check(shell + " is left out of a named one too", rexlayout.unwrapped(rexlayout.named(argv)) == ["ls", "a b"], rexlayout.unwrapped(rexlayout.named(argv)))
check("shell none is the command itself", rexlayout.shell_argv(["ls"], "none") == (["ls"], True))
check("other commands are left alone", rexlayout.unwrapped(["bash", "-l"]) == ["bash", "-l"])
argv = rexlayout.named(rexlayout.held(rexlayout.shell_argv(["ls", "a b"], "bash")[0], "/bin/dcore"))
check("what keeps the last screen is left out too", rexlayout.unwrapped(argv) == ["ls", "a b"], rexlayout.unwrapped(argv))
rec = {"address": "t1", "state": "live", "pid": 7, "argv": rexlayout.held(["ls"], "/bin/dcore"), "labels": {"rex.ended": "4 7"}}
now = rexlayout.settle({"terminals": [rec]})["terminals"][0]
check("a held program that ended is finished", (now["state"], now["exit_code"], now["argv"]) == ("finished", 4, ["ls"]), now)
check("but not one started since", rexlayout.settled(dict(rec, pid=8))["state"] == "live")
with tempfile.TemporaryDirectory() as folder:
    dcore, broken, said = folder + "/dcore", folder + "/broken", folder + "/said"
    for path, text in ((dcore, '#!/bin/sh\necho "$3" > "$0.new"; mv "$0.new" "%s"\n' % said), (broken, "#!/bin/sh\nexit 1\n")):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def hold(shell, argv, dcore):
        pid, fd = pty.fork()
        if not pid:
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            os.execv(shell, rexlayout.held(argv, dcore))
        return pid, fd

    # sh is bash on some machines and dash on others
    for shell in filter(None, map(shutil.which, ("sh", "bash", "dash", "ash"))):
        for name, argv, keys, code in (("a program that ends", ["sh", "-c", "exit 4"], b"", "4"),
                                       ("ctrl+c", [shutil.which("sleep"), "60"], b"\x03", "130"),
                                       ("ctrl+z and then ctrl+c", [shutil.which("sleep"), "60"], b"\x1a\x03", "130")):
            pid, fd = hold(shell, argv, dcore)
            for key in keys:
                time.sleep(0.5)
                os.write(fd, bytes([key]))
            end = time.monotonic() + 5
            while not os.path.exists(said) and time.monotonic() < end:
                time.sleep(0.05)
            got = open(said).read() if os.path.exists(said) else ""
            check("%s: %s leaves the terminal running" % (shell, name),
                  got == "rex.ended=%s %s\n" % (code, pid) and os.waitpid(pid, os.WNOHANG) == (0, 0), got)
            # before the wait: a program on macos does not end while its terminal has output that nobody reads
            os.close(fd)
            if got:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                os.remove(said)
    pid, fd = hold(shutil.which("sh"), ["sh", "-c", "exit 4"], broken)
    end, got = time.monotonic() + 15, (0, 0)
    while got == (0, 0) and time.monotonic() < end:
        time.sleep(0.05)
        try:
            select.select([fd], [], [], 0.05)[0] and os.read(fd, 65536)
        except OSError:
            pass
        got = os.waitpid(pid, os.WNOHANG)
    check("a program whose end cannot be told ends its terminal", got == (pid, 4 << 8), got)
    os.close(fd)
finish("layout")
