#!/usr/bin/env python3
"""inputs for the checks and the timings, the same every time. gen.py KIND [SEED]"""
import random
import sys


def wire_bench():
    """one viewer reading steadily, one reading in bursts, one that stopped, replies in between"""
    r = random.Random(1)
    out = ["open 1", "open 2", "open 3"]
    for i in range(20000):
        n = r.choice([40, 80, 200, 900, 4096, 8192, 8192])
        at = r.randrange(1 << 20)
        for ch in (1, 2, 3):
            out.append(f"data {ch} {n} {at}")
        if i % 7 == 0:
            out.append(f"control {r.choice([90, 400, 2000])} {at}")
        out.append("drain 8")
        out.append(f"credit 1 {n}")
        if i % 40 == 39:
            out.append("credit 2 200000")
            out.append("drain 40")
    return out


def wire_echo():
    """typing: a few bytes in, one small frame out"""
    r = random.Random(2)
    out = ["open 1"]
    for _ in range(100000):
        n = r.choice([1, 1, 2, 8, 30])
        out += [f"data 1 {n} {r.randrange(1 << 20)}", "drain 2", f"credit 1 {n}"]
    return out


def wire_check(seed):
    r = random.Random(seed)
    out = []
    names = ["data"] * 8 + ["lines"] * 3 + ["drain"] * 6 + ["credit"] * 5 + [
        "control", "open", "openp", "resume", "resume", "repaint", "repaint", "marker", "marker", "marker",
        "close", "finish", "relayed", "ask", "ask", "header", "rawheader"]
    for _ in range(4000):
        op = r.choice(names)
        ch = r.choice([1, 1, 2, 2, 3, 9, 4000000000])
        at = r.randrange(1 << 20)
        n = r.choice([0, 1, 9, 100, 5000, 16384, 16385, 70000, 300000, 4194304, 4194305])
        if op in ("data", "lines"):
            out.append(f"{op} {ch} {n} {at}")
        elif op == "drain":
            out.append(f"drain {r.choice([1, 2, 5, 100])}")
        elif op == "credit":
            out.append(f"credit {ch} {r.choice([0, 1, 10, 5000, 300000, 4294967295])}")
        elif op == "control":
            out.append(f"control {r.choice([1, 50, 5000])} {at}")
        elif op in ("repaint", "marker"):
            out.append(f"{op} {ch} {r.choice([3, 7])} {at}")
        elif op in ("close", "finish"):
            out.append(f"{op} {ch} {r.choice([0, 2, 60])} {at}")
        elif op == "relayed":
            out.append(f"relayed {ch} {r.randrange(2)}")
        elif op == "header":
            out.append(f"header {at}")
        elif op == "rawheader":
            out.append(f"rawheader {r.randrange(1 << 32)} {r.randrange(256)} "
                       f"{r.choice([0, 1, 16777215, 16777216, 16777217, 4294967295])}")
        else:
            out.append(f"{op} {ch}")
    if seed % 3 == 0:
        out += ["control 4194304 0"] * 17 + ["ask 1", "drain 3", "control 5 0", "drain 3"]
    out += ["credit 1 99999999", "credit 2 99999999", "credit 3 99999999", "drain 100000", "ask 1", "ask 2"]
    return out


def words(r, n):
    return " ".join("".join(r.choice("etaoinshrdlucmfwypvbgkjqxz") for _ in range(r.randrange(2, 9))) for _ in range(n))


def log_bench():
    """a build log: mostly plain text, a colored word now and then"""
    r = random.Random(3)
    out = []
    size = 0
    while size < 8 << 20:
        line = words(r, r.randrange(4, 14))
        if r.random() < 0.2:
            line = f"\x1b[{r.choice([31, 32, 33])}m{line[:6]}\x1b[0m {line}"
        out.append(line + "\r\n")
        size += len(line) + 2
    return "".join(out).encode()


def tui_bench():
    """a full-screen program repainting: a color or a cursor move every few characters"""
    r = random.Random(4)
    out = []
    size = 0
    while size < 8 << 20:
        frame = ["\x1b[?2026h\x1b[H"]
        for row in range(40):
            frame.append(f"\x1b[{row + 1};1H")
            for _ in range(r.randrange(3, 14)):
                frame.append(f"\x1b[38;2;{r.randrange(256)};{r.randrange(256)};{r.randrange(256)}m{words(r, 1)}")
            frame.append("\x1b[0m\x1b[K")
        frame.append("\x1b]2;" + words(r, 2) + "\x07\x1b[?2026l")
        text = "".join(frame)
        out.append(text)
        size += len(text)
    return "".join(out).encode()


def image_bench():
    """images sent with kitty's protocol in 4096 byte pieces"""
    r = random.Random(5)
    piece = "".join(r.choice("ABCDEFGHabcdefgh0123456789+/") for _ in range(4096))
    out = []
    for i in range(2000):
        out.append(f"\x1b_Gi={i % 40 + 1},m=1;{piece}\x1b\\")
        if i % 40 == 39:
            out.append("\x1b[c")
    return "".join(out).encode()


PIECES = [
    b"plain text ", b"\r\n", b"\x1b[31m", b"\x1b[0m", b"\x1b[c", b"\x1b[>c", b"\x1b[6n", b"\x1b[5n", b"\x1b[?2048h", b"\x1b[?2048l",
    b"\x1b[?9001h", b"\x1b[?2004;9001l", b"\x1b[?9001;1h", b"\x1b[?9001$p", b"\x1b]11;?\x07", b"\x1b]2;title\x07", b"\x1b]2;t?\x1b\\",
    b"\x1bP+q544e\x1b\\", b"\x1bP$qm\x1b\\", b"\x1bPtmux;x\x1b\\", b"\x1b7", b"\x1b\\", b"\x1b", b"\x1b[", b"\x1b_", b"\x07", b"\xe2\x9c\x8d", b"\xff\xc0",
    b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\", b"\x1b_Ga=q,i=32,e=T,U=1\x1b\\", b"\x1b_Gi=7,a=T,f=100;iVBORw0KGgo=\x1b\\",
    b"\x1b_Ga=p,i=31\x1b\\", b"\x1b_Gi=31,q=2;AA\x1b\\", b"\x1b_GI=3,a=q;AAAA\x1b\\", b"\x1b_Gi=+5;AA\x1b\\", b"\x1b_Gi=;AA\x1b\\",
    b"\x1b_Gi=4294967296;AA\x1b\\", b"\x1b_Gp=2,i=31;AA\x1b\\", b"\x1b_Gi=7,i=7;A\x1b\\", b"\x1b_;x\x1b\\", b"\x1b_G\x1b\\", b"\x1b_Gix;\x1b\\",
    b"\x1b[200~", b"\x1b[201~", b"\x1b[48;24;80;480;800t", b"\x1b[48;1;2x",
    b"\x1b[" + b"1;" * 40 + b"m", b"\x1b]52;c;" + b"A" * 600 + b"?\x07", b"\x1b_Gi=9;" + b"A" * 700 + b"\x1b\\",
]
ANSWERS = [
    b"\x1b_Gi=31;OK\x1b\\", b"\x1b_Gi=31,r=2;OK\x1b\\", b"\x1b_Gi=7;OK\x1b\\", b"\x1b_Gi=42,I=3;OK\x1b\\", b"\x1b_Gi=31,p=2;OK\x1b\\",
    b"\x1b_Gi=31;ENOENT:no image\x1b\\", b"\x1b_Gi=31;E:\x1b\\", b"\x1b_Gi=31;Error:x\x1b\\", b"\x1b_Gi=31,a=q;OK\x1b\\", b"\x1b_Gi=31,r=;OK\x1b\\",
    b"\x1b_Gi=5;OK\x1b\\", b"\x1b_Gi=9;OK\x1b\\", b"\x1b", b"_", b"Gi=31;O", b"K\x1b", b"\\", b"typing", b"\x1b[A", b"\x1b[200~\x1b_Gi=31;OK\x1b\\\x1b[201~",
    b"\x1b_;OK\x1b\\", b"\x1b_Gi=31;OK", b"\x1b[200~", b"\x1b[201~",
]


def damage(r, data):
    data = bytearray(data)
    for _ in range(r.randrange(4)):
        if not data:
            break
        at = r.randrange(len(data))
        what = r.randrange(3)
        if what == 0:
            data[at] = r.randrange(256)
        elif what == 1:
            del data[at]
        else:
            data.insert(at, r.choice([27, 92, 59, 7, 0x5b, 0x5f, r.randrange(256)]))
    return bytes(data)


def relay_check(seed):
    r = random.Random(seed)
    out = []

    def op(name, arg, body=b""):
        out.append(name + bytes([48 + arg]) + len(body).to_bytes(2, "little") + body)

    for _ in range(1500):
        k = r.random()
        if k < 0.55:
            body = b"".join(r.choice(PIECES) for _ in range(r.randrange(1, 12)))
            if seed % 2:
                body = damage(r, body)
            if r.random() < 0.3:
                body = body[: r.randrange(len(body) + 1)]
            op(b"F" if r.random() < 0.93 else b"R", r.randrange(4), body)
        elif k < 0.85:
            body = b"".join(r.choice(ANSWERS) for _ in range(r.randrange(1, 4)))
            if seed % 2 and r.random() < 0.3:
                body = damage(r, body)
            op(b"I", r.randrange(4), body)
        elif k < 0.92:
            op(b"X", 0)
        elif k < 0.94:
            op(b"L", 0)
        else:
            op(b"S", r.choice([1, 1, 1, 3, 0, 2]))
    if seed % 5 == 0:
        # a viewer that never answers
        for _ in range(4200):
            op(b"F", 0, PIECES[28])
        op(b"I", 0, ANSWERS[0])
    return b"".join(out)


KEYS = [
    b"a", b"Z", b" ", b"hello world", b"\r", b"\x7f", b"\x08", b"\x03", b"\x15", b"\t", b"\xc3\xa9", b"\xf0\x9f\x98\x80", b"\xff", b"\x1b", b"\x1b[", b"\x1b[A",
    b"\x1bOP", b"\x1bx", b"\x1b[M !!", b"\x1b[M\x1b\x1b\x1b", b"\x1b[<0;12;9M", b"\x1b[200~", b"\x1b[201~", b"\x1b[200~a paste\r\nof two\x1b[A lines\x1b[201~",
    b"\x1b[97u", b"\x1b[97;2u", b"\x1b[97:65;1:3u", b"\x1b[97;1:2u", b"\x1b[99;5u", b"\x1b[13u", b"\x1b[13;2u", b"\x1b[127u", b"\x1b[57399u", b"\x1b[;u", b"\x1b[+97u",
    b"\x1b[97;u", b"\x1b[4294967296u", b"\x1b[97;65u", b"\x1b[117;69u", b"\x1b[65;30;97;1;0;1_", b"\x1b[65;30;97;0;0;1_", b"\x1b[13;28;13;1;0;1_", b"\x1b[8;14;8;1;0;3_",
    b"\x1b[65;30;97;1;0;5_", b"\x1b[0;0;55357;1;0;1_", b"\x1b[0;0;56832;1;0;1_", b"\x1b[81;16;64;1;9;1_", b"\x1b[67;46;3;1;8;1_", b"\x1b[85;22;21;1;8_", b"\x1b[1;2;3;4;5;6;7_",
    b"\x1b[;;97;1_", b"\x1b[1;x;97;1_", b"\x1b[\xff_", b"\x1b[97\xc3u", b"\x1b]11;rgb:28/2c/34\x07", b"\x1b]11;rgb:28/2c/34\x1b\\", b"\x1b]4x", b"\x1b]", b"\x1bP1$r0m\x1b\\",
    b"\x1b_Gi=31;OK\x1b\\", b"\x1b\\", b"\x07", b"\x1b[" + b"1;" * 70, b"\x1b[48;24;80;480;800t",
]


def gate_check(seed):
    r = random.Random(seed)
    out = []

    def op(name, arg, body=b""):
        out.append(name + bytes([48 + arg]) + len(body).to_bytes(2, "little") + body)

    viewer = 1
    for _ in range(6000):
        k = r.random()
        body = b"".join(r.choice(KEYS) for _ in range(r.choice([1, 1, 1, 2, 5])))
        if seed % 2:
            body = damage(r, body)
        if r.random() < 0.1:
            viewer = r.randrange(4)
        if k < 0.88:
            if r.random() < 0.3:
                at = r.randrange(len(body) + 1)
                op(b"V", 1 + 2 * viewer, body[:at])
                body = body[at:]
            op(b"V" if r.random() < 0.9 else b"M", (r.random() < 0.9) + 2 * viewer, body)
        elif k < 0.94:
            op(b"D", 0, body)
        else:
            op(b"B", r.randrange(2))
    return b"".join(out)


def gate_bench():
    """an hour of someone at a terminal: keys one at a time, mouse reports, a paste now and then"""
    r = random.Random(6)
    out = []
    for i in range(200000):
        k = r.random()
        if k < 0.6:
            body = r.choice(b"etaoin shrdlu\r\x7f").to_bytes(1, "little")
        elif k < 0.75:
            body = b"\x1b[%d;1u" % r.randrange(97, 123)
        elif k < 0.98:
            body = b"\x1b[<35;%d;%dM" % (r.randrange(1, 200), r.randrange(1, 60))
        else:
            body = b"\x1b[200~" + words(r, 200).encode() + b"\x1b[201~"
        out.append(b"V" + b"3" + len(body).to_bytes(2, "little") + body)
    return b"".join(out)


if __name__ == "__main__":
    kind = sys.argv[1]
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    made = globals()[kind.replace("-", "_")]
    result = made(seed) if kind.endswith("check") else made()
    if isinstance(result, bytes):
        sys.stdout.buffer.write(result)
    else:
        print("\n".join(result))
