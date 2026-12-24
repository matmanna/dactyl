#!/usr/bin/env python3
"""writes snapshot.py: an empty 80x24 terminal snapshot made by libghostty-vt

  make-snapshot.py path/to/libghostty-vt.so

build the library from the ghostty commit that core/scripts/fetch-ghostty.sh pins:
  zig build -Demit-lib-vt -Doptimize=ReleaseFast
"""
import base64, ctypes as C, os, sys, zlib

SCROLLBACK_MAX_BYTES, COLS, ROWS = 27, 80, 24


def main(library):
    lib, p = C.CDLL(library), C.c_void_p
    lib.ghostty_terminal_new.argtypes = [p, C.POINTER(p), C.c_uint16, C.c_uint16]
    lib.ghostty_terminal_set.argtypes = [p, C.c_int, p]
    lib.ghostty_snapshot_encode_alloc.argtypes = [p, p, C.POINTER(p), C.POINTER(C.c_size_t)]
    term, out, size = p(), p(), C.c_size_t()
    limit = C.c_size_t(64 << 20)
    assert lib.ghostty_terminal_new(None, C.byref(term), COLS, ROWS) == 0
    assert lib.ghostty_terminal_set(term, SCROLLBACK_MAX_BYTES, C.byref(limit)) == 0
    assert lib.ghostty_snapshot_encode_alloc(term, None, C.byref(out), C.byref(size)) == 0
    blob = C.string_at(out, size.value)
    text = base64.b64encode(zlib.compress(blob, 9)).decode()
    lines = "".join('    "%s"\n' % text[i:i + 100] for i in range(0, len(text), 100))
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshot.py"), "w") as f:
        f.write('# made by make-snapshot.py with libghostty-vt (ghostty, MIT license, see README.md)\n'
                'import base64, zlib\n\nEMPTY = zlib.decompress(base64.b64decode(\n%s))\n' % lines)
    print(len(blob), "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
