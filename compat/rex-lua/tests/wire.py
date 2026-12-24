#!/usr/bin/env python3
"""awkward values through a real dactyl-lua run, python to lua and back"""
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "wire")
        numbers = ("[NaN, Infinity, -Infinity, 1e999, -0.0, 1e-07, 1e+16, 0.30000000000000004, 5e-324,"
                   " 9223372036854775808, 1000000000000000000000000000000, -12, 0]")
        strings = (b'["\\ud83d\\ude00", "\\ud800", "a\\udc00b", "\xff", "\\u0000\\u001f\\u007f", "<>&\\u2028",'
                   b' "h\\u00e9 \\\\ \\" /"]')
        args = (b'{"path": %s, "numbers": %s, "strings": %s, "keys": {"\\u00e9": 1, "": 2}}'
                % (json.dumps(path).encode(), numbers.encode(), strings))
        r = subprocess.run([os.path.join(HERE, "..", "dactyl-lua"), "do", os.path.join(HERE, "wire.lua"),
                            "--args", args], capture_output=True, timeout=60)
        if r.returncode != 0:
            sys.exit("status %d: %s" % (r.returncode, r.stderr.decode("utf-8", "replace")))
        out = json.loads(r.stdout.decode("utf-8"))
        assert out["seen"] == ["nan", "inf", "-inf", "inf", "-0", "9.9999999999999995e-08", "10000000000000000",
                               "0.30000000000000004", "4.9406564584124654e-324", "9.2233720368547758e+18", "1e+30",
                               "-12", "0"], out["seen"]
        assert out["strings"] == ["\U0001f600", "\ufffd", "a\ufffdb", "\ufffd", "\0\x1f\x7f", "<>&\u2028",
                                  "h\u00e9 \\ \" /"], out["strings"]
        assert out["keys"] == {"\u00e9": 1, "": 2}, out["keys"]
        assert out["read"] and out["ran"], (out["read"], out["ran"])
        back = out["back"]
        assert back == [1e-07, 10 ** 15, 1e21, 0.1 + 0.2, 5e-324, 2 ** 53, 1 / 3, 0, sys.float_info.max], back
        assert math.isfinite(back[-1])
        with open(path, "rb") as f:
            assert f.read().endswith("\ufffd\ufffd|".encode())


if __name__ == "__main__":
    main()
