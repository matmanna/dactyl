"""what the python tests here share"""
import subprocess
import sys
import time

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-900:]))


def finish(label):
    print("%s passed: %d, failed: %d" % (label, passed, failed))
    sys.exit(1 if failed else 0)


def run(*argv):
    p = subprocess.run(list(argv), capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while True:
        value = test()
        if value or time.monotonic() > end:
            return value
        time.sleep(0.05)
