#!/usr/bin/env python3
"""the bytecode `dactyl` keeps for rex: when it is used, when it is not, and where it is written"""
import marshal
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = tempfile.mkdtemp()
COPY = ROOT + "/copy"
HOME = ROOT + "/home"
CACHE = HOME + "/.cache/dactyl/cli"
CLI = COPY + "/rex-cli/dactyl"
WANT = "rex 0.1.0 (dactyl rex-cli, dcore not found)\nfollows: rex 1.1.0-preview.4\napi: revision 69\n"
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print(f"FAIL: {name} {detail}")


def env(**more):
    return {"PATH": "/usr/bin:/bin", "HOME": HOME, "REX_DCORE": ROOT + "/none", **more}


def run(*first, cli=CLI, **more):
    return subprocess.run([*(first or [sys.executable]), cli, "version"], env=env(**more), capture_output=True, text=True, timeout=30)


def good(name, got, want=WANT):
    check(name, got.returncode == 0 and got.stdout == want and not got.stderr, got)


def cached():
    return sorted(os.listdir(CACHE)) if os.path.isdir(CACHE) else []


def main_file():
    return next(os.path.join(CACHE, n) for n in cached() if "-rexc" in n)


def stamp():
    return os.stat(main_file()).st_ino


def plant(path, source, text, seal=True):
    """bytecode that says it was made from source and does something else"""
    from importlib.util import MAGIC_NUMBER, source_hash
    body = marshal.dumps(compile(text, "planted", "exec"))
    with open(source, "rb") as f:
        data = MAGIC_NUMBER + b"\1\0\0\0" + source_hash(f.read()) + body + (source_hash(body) if seal else b"")
    with open(path, "wb") as f:
        f.write(data)


def fresh():
    shutil.rmtree(HOME, ignore_errors=True)
    os.makedirs(HOME)


for part in ("rex-cli", "rex-lua"):
    shutil.copytree(os.path.join(HERE, "..", part), f"{COPY}/{part}", ignore=shutil.ignore_patterns("__pycache__", "tests"))
REX = COPY + "/rex-cli/rex"
try:
    fresh()
    good("no write with -B", run(sys.executable, "-B"))
    check("nothing is written with -B", not os.path.exists(HOME + "/.cache"))
    good("the first run", run())
    check("it keeps rex and what rex imports", len(cached()) >= 4, cached())
    check("the files are private", os.stat(CACHE).st_mode & 0o777 == 0o700
          and all(os.stat(os.path.join(CACHE, n)).st_mode & 0o777 == 0o600 for n in cached()))
    check("nothing is written beside the source", not any("__pycache__" in d for _, d, _ in os.walk(COPY)))
    first = stamp()
    good("the second run", run())
    check("it writes nothing again", stamp() == first)
    link = ROOT + "/rex-open"
    os.symlink(CLI, link)
    got = subprocess.run([link, "--help"], env=env(), capture_output=True, text=True)
    check("the name it is called by still counts", got.returncode == 0 and "open" in got.stdout, got)

    plant(main_file(), REX, "print('from the cache')")
    good("the cache is what runs", run(), "from the cache\n")
    os.chmod(main_file(), 0o666)
    good("a file others can write to is not used", run())
    plant(main_file(), REX, "print('from the cache')")
    os.chmod(CACHE, 0o777)
    good("nor one in a folder others can write to", run())
    before = stamp()
    os.unlink(main_file())
    good("which is not written to", run())
    check("and stays without it", not any("-rexc" in n for n in cached()), before)
    os.chmod(CACHE, 0o700)
    run()

    whole = open(main_file(), "rb").read()
    flipped = bytearray(whole)
    flipped[len(whole) // 2] ^= 255
    for name, data in (("empty", b""), ("cut short", whole[:9000]), ("only a header", whole[:16]), ("zeroed", whole[:16] + bytes(len(whole) - 16)),
                       ("changed in the middle", bytes(flipped)), ("another python's", b"\0\0\0\0" + whole[4:])):
        with open(main_file(), "wb") as f:
            f.write(data)
        good(f"a file that is {name}", run())
        check(f"a file that is {name} is replaced", open(main_file(), "rb").read()[:16] == whole[:16])

    names = cached()
    st = os.stat(REX)
    with open(REX) as f:
        text = f.read()
    with open(REX, "w") as f:
        f.write(text.replace('VERSION = "0.1.0"', 'VERSION = "0.2.0"'))
    os.utime(REX, ns=(st.st_atime_ns, st.st_mtime_ns))
    good("new source with the old size and time is seen", run(), WANT.replace("0.1.0", "0.2.0"))
    check("and takes the old one's place", cached() == names, cached())
    with open(REX, "w") as f:
        f.write(text)

    for i in range(60):
        path = f"{CACHE}/old{i}"
        open(path, "w").close()
        os.utime(path, (1000 + i, 1000 + i))
    os.unlink(main_file())
    run()
    check("old files are cleared out", len(cached()) <= 40 and any("-rexc" in n for n in cached()), len(cached()))

    fresh()
    many = [subprocess.Popen([sys.executable, CLI, "version"], env=env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(12)]
    outs = [p.communicate(timeout=60) for p in many]
    check("12 first runs at once", all(o == (WANT, "") for o in outs), outs)
    check("leave no temporary files", all(n.endswith(".pyc") for n in cached()), cached())

    if os.geteuid():
        fresh()
        os.chmod(HOME, 0o500)
        good("a home that cannot be written", run())
        os.chmod(HOME, 0o700)
        good("a cache path owned by someone else", run(XDG_CACHE_HOME="/usr/x"))
    good("a cache path that is a file", run(XDG_CACHE_HOME=REX))
    good("a relative cache path is ignored", run(XDG_CACHE_HOME="here"))
    check("and the usual one is used", bool(cached()) and not os.path.exists("here"))

    # as the nix package does it: a read-only folder compiled when it was built
    fresh()
    modules = [f"{part}/{n}" for part in ("rex-cli", "rex-lua") for n in sorted(os.listdir(f"{COPY}/{part}")) if n.endswith(".py")]
    for name in ("rex-cli/rex", *modules):
        made = py_compile.compile(f"{COPY}/{name}", doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        if name.endswith("rex"):
            beside = made
    os.chmod(COPY + "/rex-cli", 0o555)
    good("bytecode beside the source", run())
    check("needs no cache", not cached(), cached())
    plant(beside, REX, "print('beside')", seal=False)
    good("is what runs", run(), "beside\n")
    os.chmod(beside, 0o666)
    good("unless others can write to it", run())
    os.chmod(COPY + "/rex-cli", 0o755)
finally:
    shutil.rmtree(ROOT, ignore_errors=True)
print(f"passed {passed}, failed {failed}")
sys.exit(bool(failed))
