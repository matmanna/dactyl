"""app-icon.svg as a macos icon file: build_icns.py <app-icon.svg> <out.icns>

macos leaves a margin around an app's icon, so the art is 824 of 1024 wide. needs rsvg-convert: the sips of macos 15 draws this svg wrong
"""
import re
import struct
import subprocess
import sys

KINDS = (("ic11", 32), ("ic12", 64), ("ic07", 128), ("ic13", 256), ("ic08", 256), ("ic14", 512), ("ic09", 512))

source, out = sys.argv[1:]
art = open(source).read()
art = re.sub(r"<svg[^>]*>", '<svg x="100" y="100" width="824" height="824" viewBox="0 0 64 64">', art, count=1)
framed = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">%s</svg>' % art
made = b""
for kind, size in KINDS:
    png = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size)], input=framed.encode(), stdout=subprocess.PIPE, check=True).stdout
    made += struct.pack(">4sI", kind.encode(), len(png) + 8) + png
with open(out, "wb") as f:
    f.write(struct.pack(">4sI", b"icns", len(made) + 8) + made)
