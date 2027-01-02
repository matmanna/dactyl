"""dactyl prompts: what agents wait for, a person's answer to a permission prompt, and text for one that is ready"""

import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
import zlib

import hostos

TITLES = ("Bash command", "Create file", "Edit file")
FOOT = "tab to amend \u00b7 esc to cancel"
OPTION = re.compile(r" (?:\u276f| ) (\d)\. (.+)")
QUESTION_FOOT = re.compile("\u2191/\u2193 to navigate \u00b7 (?:\u2190/\u2192 to switch \u00b7 )?enter to (select|submit)"
                           "(?: \u00b7 ctrl\\+g to edit in .+)? \u00b7 esc to cancel")
CHOICE = re.compile(r"  (\u276f| ) (\d)\. (.+)")
PLAN_FOOT = re.compile("ctrl\\+g to edit in .+ \u00b7 esc to cancel")
PLAN_CHOICE = re.compile(r"   (\u276f| ) (\d)\. (.+)")
OWN = {"question": "Type something else", "plan": "Tell Claude what to change"}
RULE = re.compile("[\u256d\u2570]?[\u2500\u2501\u2550\u2580\u2584]{10,}.*")
MARKS = "\u276f\u203a>"
PASTED = re.compile(r"\[Pasted text #\d+(?: \+(\d+) lines)?\]")
GEMINI_HINT = "Type your message or @path/to/file"
PI_PASTED = re.compile(r"\[paste #\d+ (?:\+(\d+) lines|(\d+) chars)\]")
PI_RULE = re.compile("\u2500{3,}(?: (?:\u2191|\u2193) (\\d+) more \u2500*)?|\u2500{2,} .+ \u2500{2,}")
PI_SCRIPT = re.compile(r".*?/(@oh-my-pi/)?pi-coding-agent/(?:dist|src)/(?:[\w-]+/)*[\w-]+\.[cm]?[jt]s")
OMP_GUTTER = "\u2570\u2500 "
OMP_BRAND = ("\u03c0", "\U000f0d57", "p")
OMP_CHIP = re.compile(r"\S+ #\d+")
OMP_CARD = re.compile("\u2570\u2500* (?:\\+(\\d+) lines|(\\d+) chars) \u2500*\u256f")
GEMINI_PASTED = re.compile(r"\[Pasted Text: (\d+) (lines|chars)\]")
SGR = re.compile("\x1b\\[([\\d;:]*)m")
READY = ("done", "idle", "error")
RUNNERS = re.compile(r"(node|bun|deno|[Pp]ython[\d.]*|sh|bash|env)")
# where /proc does not say who reads the terminal
FULL_SCREEN = re.compile(r"(n?vim?|view|nano|pico|emacs(client)?|hx|helix|micro|kak|ed|less|more|most|man|fzf|top|htop)")
AGENTS = {"aider", "amp", "bob", "claude", "codex", "copilot", "crush", "droid", "gemini", "goose", "kimi", "omp", "opencode", "pi", "qwen"}
# what these agents show while they wait for permission. none of the last four tells the terminal
SIGNS = (("esc to cancel", "1. Yes"), ("Press enter to confirm or esc to cancel",), ("Allow once", "Reject"),
         ("Allow for Session", "Deny"), ("Approve Once",))


def parse(screen):
    """(what is asked, the key for yes, the key for no, the options) of claude code's permission dialog, or None unless all of it shows"""
    lines = [line.rstrip() for line in screen.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    if not lines or lines.pop().strip() != FOOT:
        return None
    first = next((i for i in range(len(lines) - 1, -1, -1) if (m := OPTION.fullmatch(lines[i])) and m[1] == "1"), None)
    top = next((i for i in range((first or 0) - 1, -1, -1) if re.fullmatch("\u2500{20,}", lines[i])), None)
    if top is None:
        return None
    options, wrapped = [], {}
    for line in filter(None, lines[first:]):
        found = OPTION.fullmatch(line)
        if found and int(found[1]) == len(options) + 1:
            options.append(found[2])
        elif not line.startswith("      "):
            return None
        else:
            wrapped[len(options) - 1] = wrapped.get(len(options) - 1, "") + " " + line.strip()
    asked = lines[top + 1:first]
    while asked and not asked[-1]:
        asked.pop()
    dashes = [line for line in asked if re.fullmatch("\u254c+", line)]
    if (options[0] != "Yes" or options[-1] != "No" or options.count("No") != 1
            or len(dashes) != 2 or any(len(d) != len(lines[top]) for d in dashes)
            or asked[0].strip() not in TITLES or not asked[-1].startswith(" Do you want to ")
            or any("cannot be shown in full" in line for line in asked)
            or not all(line.isprintable() for line in lines[top + 1:])):
        return None
    return ("\n".join("" if line in dashes else line[1:] for line in asked), "1", str(len(options)),
            [option + wrapped.get(i, "") for i, option in enumerate(options)])


def parse_question(screen):
    """(what is asked, the options, the one that takes text, whether the cursor is on that one) of claude code's question
    or plan dialog, or None unless all of it shows. options are (label, what it says under the label)"""
    lines = [line.rstrip() for line in screen.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    foot = lines.pop().strip() if lines else ""
    plan = bool(PLAN_FOOT.fullmatch(foot))
    if not plan and not QUESTION_FOOT.fullmatch(foot):
        return None
    choice, indent, ruler = (PLAN_CHOICE, " " * 8, "\u2594{20,}") if plan else (CHOICE, " " * 7, "\u2500{20,}")
    first = next((i for i in range(len(lines) - 1, -1, -1) if (m := choice.fullmatch(lines[i])) and m[2] == "1"), None)
    top = next((i for i in range((first or 0) - 1, -1, -1) if re.fullmatch(ruler, lines[i])), None)
    if top is None or not re.match(r"   Ready to code\?$" if plan else "  Ask(?: \u00b7|  )", lines[top + 1]):
        return None
    options, at = [], None
    for line in filter(None, lines[first:]):
        found = choice.fullmatch(line)
        if found and int(found[2]) == len(options) + 1:
            options.append((found[3], []))
            at = len(options) if found[1] != " " else at
        elif line.startswith(indent) and options:
            options[-1][1].append(line.strip())
        else:
            return None
    if plan:
        # a plan that does not fit is cut at an arrow, and the rule at that end is missing
        shown = [line for line in lines[top + 2:first] if line]
        edges = [i for i, line in enumerate(shown) if re.fullmatch("  \u254c+", line)]
        end = next((i for i, line in enumerate(shown) if re.fullmatch("  \u2500+", line) and i > 0), 0)
        if len(shown) < 4 or 1 not in edges or end - 1 not in edges[1:] or any(line[-1] in "\u2191\u2193" for line in shown[:end]):
            return None
    asked = [line[3 if plan else 2:] for line in lines[top + 2:first]
             if line and not (plan and re.fullmatch("  [\u2500\u254c]+", line))]
    if (len(options) < 2 or not asked or any(label.startswith("[") for label, _ in options)
            or not all(line.isprintable() for line in lines[top + 1:])):
        return None
    writes = foot.find("enter to submit") >= 0 or plan and at == len(options)
    own = str(len(options)) if writes or options[-1][0] == OWN["plan" if plan else "question"] else None
    if own and not writes:
        options[-1] = (options[-1][0], [])
    options[-1] = (options[-1][0], [line for line in options[-1][1] if line != "shift+tab to approve with this feedback"])
    return "\n".join(asked), [(label, " ".join(more)) for i, (label, more) in enumerate(options, 1)], own, writes


def offered(options):
    return [f"{label}: {more}" if more else label for label, more in options]


def tag(since, *parts):
    """names one state of one terminal. clients/linux/shared/dactyl-prompt.js makes the same one"""
    return f"{since}-{zlib.crc32(chr(10).join(parts).encode()):08x}"


def named(path):
    """the program a script is. an agent that its runtime starts again shows the file inside its package"""
    if script := PI_SCRIPT.fullmatch(path):
        return "omp" if script[1] else "pi"
    return os.path.basename(path)


def runs_agent(rec):
    argv = (rec.get("foreground") or {}).get("argv") or rec.get("argv") or []
    return any(named(a) in AGENTS for a in argv[:2])


def shows_prompt(screen):
    """a guess from the screen, for agents that do not report what they are doing"""
    end = "\n".join([line for line in screen.split("\n") if line.strip()][-16:])
    return any(all(word in end for word in sign) for sign in SIGNS)


def report(rec):
    """the record that says it waits for a person, or None"""
    status = rec.get("status")
    if status:
        return status if status.get("state") == "blocked" else None
    return next((s for s in (rec.get("records") or {}).values() if s.get("state") == "blocked"), None)


CONSOLE = "Console: "
IN_CONSOLE = ("omp", "pi", "claude", "codex", "opencode", "crush", "gemini", "bob")
ADMIN = ("auth", "config", "install", "login", "logout", "mcp", "plugin", "setup", "uninstall", "update")


def console(said):
    """the command omp's bash tool shows as waiting for keys, or None. as consoleOf in dactyl-status.js"""
    msg = said.get("msg") or ""
    if said.get("app") != "omp" or said.get("kind") != "question" or not msg.startswith(CONSOLE):
        return None
    return msg[len(CONSOLE):].split("\n")[0].strip()


def runs_in_console(command):
    """an agent there reads keys the whole time. as runsAgent in dactyl-status.js"""
    command = re.sub(r"""^cd\s+("[^"]*"|'[^']*'|[^\s;&|]+)\s*&&\s*""", "", command)
    if re.search(r"[;&|]", re.sub(r""""(\\.|[^"\\])*"|'[^']*'""", "", command)):
        return False
    words = command.split()
    while words and re.match(r"\w+=", words[0]):
        words.pop(0)
    return bool(words) and words[0].split("/")[-1] in IN_CONSOLE and (len(words) == 1 or words[1] not in ADMIN)


def look(call, address):
    """what the program in this terminal waits for, or None. `id` is there only when it can be answered from here"""
    for _ in range(3):
        rec = call("terminal.get", {"terminal": address})
        if rec.get("state") != "live":
            return None
        said = report(rec)
        if not said and (rec.get("status") or not runs_agent(rec)):
            return None
        screen = call("terminal.read", {"terminal": address, "lines": 0, "unwrap": False})["text"]
        after = call("terminal.get", {"terminal": address})
        facts = [rec.get(k) for k in ("address", "created_ms", "pid", "turn", "status", "status_ms")]
        if facts == [after.get(k) for k in ("address", "created_ms", "pid", "turn", "status", "status_ms")]:
            break
    else:
        return None
    if not said and not shows_prompt(screen):
        return None
    said = said or {"kind": "permission"}
    command = console(said)
    if command is not None:
        if runs_in_console(command):
            return None
        said = {**said, "msg": "Command waits for input: " + command}
    got = {"terminal": rec["address"], "name": rec.get("name"), "agent": said.get("app") or None, "state": "blocked",
           "kind": said.get("kind"), "says": said.get("msg") or None, "folder": rec.get("cwd"),
           "since_ms": rec.get("status_ms"), "can_answer": False, "can_reply": False}
    found = None
    # another machine is a slow line: the screen could change before the key gets there
    here = "/" not in rec["address"] and rec.get("status") and said.get("app") == "claude-code"
    if here and said.get("kind") == "permission":
        found = parse(screen)
    asked = parse_question(screen) if here and not found and said.get("kind") in ("question", "permission") else None
    if asked and not asked[3]:
        text, options, own, _ = asked
        return {**got, "can_answer": True, "can_reply": bool(own), "text": text, "own": own,
                "id": tag(rec["status_ms"], text, *(label for label, _ in options)),
                "options": offered(options)}
    if not found:
        return {**got, "text": "\n".join([line for line in screen.split("\n") if line.strip()][-24:])}
    text, yes, no, options = found
    ident = hashlib.sha256(json.dumps([facts, text], sort_keys=True).encode()).hexdigest()[:16]
    return {**got, "can_answer": True, "id": ident, "text": text, "yes": yes, "no": no, "options": options}


def waiting(call, records):
    """every prompt in these terminals"""
    out = []
    for rec in records:
        if rec.get("state") == "live" and (report(rec) or not rec.get("status") and runs_agent(rec)):
            found = look(call, rec["address"])
            if found:
                out.append(found)
    return out


def finished(records):
    """agents on this computer that ended their turn, so a reply starts the next one"""
    return [{"terminal": rec["address"], "name": rec.get("name"), "agent": rec["status"].get("app") or None,
             "state": rec["status"]["state"], "kind": None, "says": rec["status"].get("msg") or None,
             "folder": rec.get("cwd"), "since_ms": rec.get("status_ms"), "can_answer": False, "can_reply": True,
             "id": tag(rec.get("status_ms"), "")}
            for rec in records if rec.get("state") == "live" and "/" not in rec["address"]
            and (rec.get("status") or {}).get("state") in READY]


def public(p):
    return {k: v for k, v in p.items() if k not in ("yes", "no", "own")}


def reads_terminal(pid, name):
    """whether this process takes keys from a terminal. a pager may have its text on 0 and the keys on another number"""
    if hostos.MAC:
        import macproc
        try:
            return any(n not in (1, 2) and path.startswith("/dev/tty") for n, path, _ in macproc.files(pid))
        except PermissionError:
            return True
        except OSError:
            return False
    try:
        numbers = [n for n in os.listdir(f"/proc/{pid}/fd") if n not in ("1", "2")]
    except PermissionError:
        return True
    except OSError:
        return not os.path.isdir("/proc/self/fd") and bool(FULL_SCREEN.fullmatch(name))
    for n in numbers:
        try:
            if re.match(r"/dev/(pts/|tty)", os.readlink(f"/proc/{pid}/fd/{n}")):
                return True
        except OSError:
            pass
    return False


def program(rec):
    """the name of the program in front. macos gives a script its interpreter's name, linux the script's"""
    front = rec.get("foreground") or {}
    name, argv = front.get("name") or os.path.basename((rec.get("argv") or [""])[0]), front.get("argv") or []
    script = named(argv[1]) if len(argv) > 1 else ""
    return script if script in AGENTS and RUNNERS.fullmatch(name) else name


def in_front(rec):
    """whether the agent that reported runs in the front of its terminal, and nothing it started takes the keys there.
    core looks twice a second and a shell would run the text as a command, so this asks the system"""
    try:
        listed = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "pgid=", "-o", "tpgid=", "-o", "stat=", "-o", "args="],
                                capture_output=True, text=True, errors="replace", timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    rows = {r[0]: r for line in listed.split("\n") if len(r := line.split(None, 5)) == 6}
    front = rows.get(str(rec.get("pid")), [None] * 4)[3]
    app = (rec.get("status") or {}).get("app") or ""
    names, agents = {}, []
    for pid, _, group, _, stat, args in rows.values():
        if group != front or stat[0] in "ZX":
            continue
        words = [named(w) for w in args.split()[:2]]
        names[pid] = words[1] if len(words) > 1 and RUNNERS.fullmatch(words[0]) else words[0]
        if names[pid] in AGENTS or app and (app == names[pid] or app.startswith(names[pid] + "-")):
            agents.append(pid)
    own = set(agents)
    for pid in agents:
        # what started the agent, such as a shell script, waits for it
        while (pid := rows[pid][1]) in names and pid not in own:
            own.add(pid)
    return bool(agents) and not any(reads_terminal(pid, name) for pid, name in names.items() if pid not in own)


def cells(line):
    """a styled line as (character, whether it is dim, whether it has the block cursor, its color)"""
    out = []
    ink = None
    faint = grey = block = False
    for i, part in enumerate(SGR.split(line.rstrip("\r"))):
        if not i % 2:
            out += [(c, faint or grey, block, ink) for c in part]
            continue
        codes = [int(c or 0) for c in part.replace(":", ";").split(";")]
        while codes:
            code = codes.pop(0)
            if code in (38, 48, 58):
                size = {2: 4, 5: 2}.get(codes[0] if codes else 0, 0)
                color = codes[1:size]
                del codes[:size]
                if code == 38:
                    ink = tuple(color)
                    grey = size == 4 and len(set(color)) == 1 and 60 <= color[0] <= 190 or size == 2 and 232 <= max(color, default=0) < 250
            elif code == 0:
                faint = grey = block = False
                ink = None
            elif code in (2, 22):
                faint = code == 2
            elif code in (7, 27):
                block = code == 7
            elif 30 <= code <= 39 or 90 <= code <= 97:
                grey = code == 90
                ink = None if code == 39 else (code,)
    return out


def trim(row):
    ends = [i for i, (c, *_) in enumerate(row) if c.strip("\u2502\u2503").strip()]
    return row[ends[0]:ends[-1] + 1] if ends else []


def pi_input(rows):
    """pi draws no mark: its input is what the last two rules hold. rows above that do not fit are only counted"""
    texts = ["".join(c for c, *_ in row).rstrip() for row in rows]
    rules = [i for i, text in enumerate(texts) if PI_RULE.fullmatch(text)]
    end = rules[-1] if rules else 0
    # its rules are as wide as the pane, and a line someone typed is not
    top = next((i for i in reversed(rules[:-1]) if len(texts[i]) == len(texts[end])), None)
    if top is None:
        return None
    if PI_RULE.fullmatch(texts[end])[1]:
        return CUT
    held = "\n".join(text.strip() for text in texts[top + 1:end]).strip()
    return CUT + held if PI_RULE.fullmatch(texts[top])[1] else held


def omp_input(rows):
    """the rows from omp's corner on, as its default shape draws them. what it offers to write there has the color of
    its name in the row above, which is dim while it is idle"""
    texts = ["".join(c for c, *_ in row) for row in rows]
    at = next((i for i in range(len(texts) - 1, 0, -1) if texts[i].startswith(OMP_GUTTER.rstrip())), None)
    name = next((cell for cell in rows[at - 1] if cell[0].strip()), None) if at else None
    if not name or name[0] not in OMP_BRAND:
        return None
    end = at + 1
    while end < len(texts) and texts[end].startswith("   "):
        end += 1
    inside = [row[3:] for row in rows[at:end]]
    kept = [[cell for cell in row if cell[3] != name[3]] for row in inside]
    left = [cell for row in kept for cell in row if cell[0].strip()]
    # a tip: a key in the color of the corner, far from the start, and dim words
    if len(kept) == 1 and kept[0] != inside[0] and inside[0][0][0] == " " and all(cell[3] == rows[at][0][3] for cell in left):
        return ""
    held = "\n".join("".join(c for c, *_ in row).strip() for row in kept).strip()
    if OMP_CHIP.fullmatch(held):
        cards = [found for text in texts[:at] if (found := OMP_CARD.fullmatch(text.strip()))]
        if len(cards) == 1:
            return f"[paste #1 +{cards[0][1]} lines]" if cards[0][1] else f"[paste #1 {cards[0][2]} chars]"
    return held


def input_of(styled, app=None):
    """what the agent's input holds: the last part of the screen between two rules that starts with a prompt mark.
    None when there is none, or when a hint and a draft look the same there"""
    rows = [cells(line) for line in styled.split("\n")]
    if app in OWN_INPUT:
        return OWN_INPUT[app](rows)
    texts = ["".join(c for c, *_ in row).strip() for row in rows]
    rules = [i for i, text in enumerate(texts) if RULE.fullmatch(text)]
    for top, end in reversed(list(zip(rules, rules[1:]))):
        inside = [trim(row) for row in rows[top + 1:end]]
        mark = inside[0][0][0] if inside and inside[0] else ""
        if mark == "!":
            # text there is a command for a shell
            return "\n".join(texts[top + 1:end])
        if not mark or mark not in MARKS:
            continue
        first = inside[0][1:]
        if first and first[0][0].isspace() and not first[0][2]:
            first = first[1:]
        inside[0] = first
        if mark == ">":
            text = "\n".join("".join(c for c, *_ in row).strip() for row in inside).strip()
            # gemini cli's hint has a color of the theme, and starts after the cursor
            if first and first[0][2] and len(text) > 1:
                return "" if first[0][0].isspace() and text == GEMINI_HINT else None
            return text
        # claude code's hint is dim, but for its first letter under the cursor
        after = [cell for row in inside for cell in row if cell[0].strip()]
        if after and after[0][2]:
            after = after[1:]
        if after and all(dim for _, dim, *_ in after):
            return ""
        return "\n".join("".join(c for c, dim, *_ in row if not dim).strip() for row in inside).strip()
    return None


CUT = "\x00"
OWN_INPUT = {"pi": pi_input, "omp": omp_input}


def holds(found, text):
    """whether an input holds this text and nothing else. a long paste shows as its number of lines or characters"""
    if found is None:
        return False
    if (short := PASTED.fullmatch(found)) and int(short[1] or 0) == text.count("\n"):
        return True
    if (short := GEMINI_PASTED.fullmatch(found)) and int(short[1]) == (text.count("\n") + 1 if short[2] == "lines" else len(text)):
        return True
    if short := PI_PASTED.fullmatch(found):
        # these two count as javascript does, and pi makes a tab four spaces first
        sizes = [len(t.encode("utf-16-le")) // 2 for t in (text, text.replace("\t", "    "))]
        return int(short[1]) == text.count("\n") + 1 if short[1] else int(short[2]) in sizes
    if found.startswith(CUT):
        return len(found) > 1 and "".join(text.split()).endswith("".join(found[1:].split()))
    return "".join(found.split()) == "".join(text.split())


# ---- the command line

def title(p):
    return (p["name"] or p["terminal"]) + (f" in {p['folder']}" if p["folder"] else "")


def clean(text):
    return "".join(c if c.isprintable() or c == "\n" else "?" for c in text)


def confirm(rex, p, word):
    """a person reads the prompt and types a number that only the screen shows"""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise rex.Fail(rex.FAILED, "rex: only a person at a terminal can answer a prompt")
    import termios
    number = str(100 + secrets.randbelow(900))
    # core refuses text for a terminal that waits for a person, so no app can type the number
    inside = bool(os.environ.get("DC_TERMINAL_ID"))
    try:
        if inside:
            sys.stdout.write("\x1b]7501;state=blocked:kind=question:app=dactyl\x1b\\")
        rex.emit(clean(title(p)))
        rex.emit()
        rex.emit(clean(p["text"]))
        rex.emit()
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
        sys.stdout.write(f"Type {number} to {word}: ")
        sys.stdout.flush()
        return sys.stdin.readline().strip() == number
    finally:
        if inside:
            sys.stdout.write("\x1b]7501;state=clear\x1b\\")
            sys.stdout.flush()


def answer(rex, ctx, p, press):
    """press the key for this exact prompt, or raise when another one, or none, is on the screen"""
    def key(call):
        now = look(call, p["terminal"])
        if not now or now.get("id") != p["id"]:
            raise rex.Fail(rex.FAILED, "rex: the prompt changed, so nothing was sent")
        return press.encode()

    rex.raw_input(ctx, p["terminal"], key)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        now = look(ctx.core.call, p["terminal"])
        if not now or now.get("id") != p["id"]:
            return
        time.sleep(0.1)
    raise rex.Fail(rex.FAILED, "rex: the answer was sent, but the prompt is still there. go to its pane")


def until(test, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.1)
    return False


# the window looks for this one
UNREAD = "rex: its input could not be read, so nothing was sent"
KEPT = "enter was pressed, but its input still has text. go to its pane"
TYPED = "the text is typed in its pane but was not sent"


def modes(call, address):
    return {m["mode"] for m in call("terminal.modes", {"terminal": address})["modes"] if m["on"]}


def paste_and_enter(rex, ctx, address, text, before, written, enter, gone, kept=lambda: KEPT):
    """before() raises when the text must not be typed. written(call): whether the text, and only it, is in the input.
    enter(call) raises when it must not be sent. gone(call): whether the input let go of it.
    enter is what sends it, so the program in front and the input are looked at again right before that"""
    def paste(call):
        if not in_front(call("terminal.get", {"terminal": address})):
            raise rex.Fail(rex.FAILED, "rex: another program runs in its pane now, so nothing was sent")
        if 2004 not in modes(call, address):
            raise rex.Fail(rex.FAILED, "rex: this program does not take pasted text, so nothing was sent")
        before(call)
        return f"\x1b[200~{text}\x1b[201~".encode()

    def front(call):
        if not in_front(call("terminal.get", {"terminal": address})):
            raise rex.Fail(rex.FAILED, f"rex: {TYPED}: another program runs there now")

    def press(call):
        try:
            seen = until(lambda: written(call), 3)
            front(call)
            if not seen or not written(call):
                raise rex.Fail(rex.FAILED, f"rex: {TYPED}: its input does not show that text alone")
            enter(call)
            # last, as a shell there would run the text
            front(call)
        except rex.Fail as e:
            raise e if TYPED in e.message else rex.Fail(rex.FAILED, f"rex: {TYPED}: {e.message.removeprefix('rex: ')}")
        return b"\r"

    rex.raw_input(ctx, address, paste)
    rex.raw_input(ctx, address, press)
    if not until(lambda: gone(ctx.core.call), 5):
        raise rex.Fail(rex.FAILED, f"rex: {kept()}")


def answer_question(rex, ctx, p, text):
    """choose the option that takes text, type there and press enter. each step looks first: on another prompt a key
    could say yes"""
    address = p["terminal"]

    def on_own(call):
        """what is on the option that takes text while the cursor is there, or None"""
        found = parse_question(call("terminal.read", {"terminal": address, "lines": 0, "unwrap": False})["text"])
        if found and found[3] and found[0] == p["text"] and offered(found[1])[:-1] == p["options"][:-1]:
            return " ".join(found[1][-1])
        return None

    def choose(call):
        now = look(call, address)
        if not now or now.get("id") != p["id"]:
            raise rex.Fail(rex.FAILED, "rex: the question changed, so nothing was sent")
        return p["own"].encode()

    def before(call):
        if not until(lambda: (on_own(call) or "").strip() in OWN.values(), 3):
            raise rex.Fail(rex.FAILED, "rex: the question changed, so the text was not sent")

    rex.raw_input(ctx, address, choose)
    paste_and_enter(rex, ctx, address, text, before, lambda call: holds((on_own(call) or "").strip() or None, text), lambda call: None,
                    lambda call: on_own(call) is None)


def next_turn(rex, ctx, rec, text, unread):
    """unread: type also where the input cannot be read. a draft that is seen is refused all the same"""
    address, was = rec["address"], tag(rec["status_ms"], "")
    blind = False

    def held(call):
        return input_of(call("terminal.read", {"terminal": address, "lines": 0, "unwrap": False, "format": "vt"})["text"],
                        rec["status"].get("app"))

    def same(call):
        now = call("terminal.get", {"terminal": address})
        if now.get("state") != "live" or (now.get("status") or {}).get("state") not in READY or tag(now["status_ms"], "") != was:
            raise rex.Fail(rex.FAILED, "rex: the agent moved on since you read it, so nothing was sent")

    def before(call):
        nonlocal blind
        same(call)
        found = held(call)
        if found:
            raise rex.Fail(rex.FAILED, "rex: there is unsent text in its input, so nothing was sent")
        blind = found is None
        if blind and not unread:
            raise rex.Fail(rex.FAILED, UNREAD)

    def written(call):
        found = held(call)
        return blind and found is None or holds(found, text)

    def enter(call):
        try:
            same(call)
        except rex.Fail:
            raise rex.Fail(rex.FAILED, f"rex: {TYPED}: the agent moved on")

    def gone(call):
        now = call("terminal.get", {"terminal": address})
        return tag(now["status_ms"], "") != was or not blind and (now.get("state") != "live" or not held(call))

    def pressed(call):
        enter(call)
        if blind:
            # nothing on the screen says that the paste was taken in
            time.sleep(max(0.5, (rec.get("paste_gap_ms") or 0) / 1000))
            enter(call)

    paste_and_enter(rex, ctx, address, text, before, written, pressed, gone,
                    lambda: "the text is typed in its pane, but it could not be confirmed that it was sent" if blind else KEPT)


def reply(rex, ctx, address, text, ident, unread=False):
    """send text to an agent that ended its turn or asks a question, or raise and say why not"""
    call = ctx.core.call
    text = text.rstrip("\n")
    if not text.strip():
        raise rex.Fail(rex.USAGE, "rex: there is no text to send")
    if any(c < " " and c not in "\n\t" or "\x7f" <= c < "\xa0" for c in text):
        raise rex.Fail(rex.USAGE, "rex: the text has control characters, so nothing was sent")
    if "/" in address:
        raise rex.Fail(rex.FAILED, "rex: the agent is on another machine, so nothing was sent. reply in its pane")
    rec = call("terminal.get", {"terminal": address})
    p = look(call, address)
    state = (rec.get("status") or {}).get("state")
    if rec.get("state") != "live":
        raise rex.Fail(rex.NOT_FOUND, f"rex: {address} has ended, so nothing was sent")
    if p and not p["can_reply"]:
        raise rex.Fail(rex.FAILED, "rex: text could answer the prompt it shows, so nothing was sent")
    if not p and not state:
        raise rex.Fail(rex.FAILED, "rex: this program does not report when it is ready for text, so nothing was sent")
    if not p and state not in READY:
        raise rex.Fail(rex.FAILED, f"rex: the agent is {state}, so nothing was sent")
    if ident and ident != (p["id"] if p else tag(rec["status_ms"], "")):
        raise rex.Fail(rex.FAILED, "rex: the agent moved on since you read it, so nothing was sent")
    if not in_front(rec):
        raise rex.Fail(rex.FAILED, "rex: another program runs in its pane now, so nothing was sent")
    if p:
        return answer_question(rex, ctx, p, text)
    next_turn(rex, ctx, rec, text, unread)


def command(rex, verb, ctx, opts, pos):
    if verb == "ls":
        records = ctx.core.call("terminal.list", {}).get("terminals", [])
        found = waiting(ctx.core.call, records) + (finished(records) if opts.get("all") else [])
        if opts.get("json"):
            return rex.emit_json({"prompts": [public(p) for p in found]})
        if not found:
            return rex.emit("no agent is waiting")
        return rex.table(["TERMINAL", "NAME", "WAITS FOR", "ANSWER HERE"],
                         [[p["terminal"], p["name"] or "-", clean(p["says"] or p["kind"] or ("input" if p["state"] == "blocked" else "a reply"))[:70],
                           "yes" if p["can_answer"] or p["can_reply"] else "no"] for p in found])
    takes = {"reply": 2, "pick": 2}.get(verb, 1)
    if len(pos) != takes and not (verb == "reply" and len(pos) == 1):
        raise rex.Fail(rex.USAGE, f"rex: prompts {verb} takes one TERMINAL" + {"reply": " and one TEXT (quote it)", "pick": " and one NUMBER"}.get(verb, ""))
    addr = rex.pick_block(ctx, {}, pos[0])["addr"]
    if verb == "reply":
        reply(rex, ctx, addr, pos[1] if len(pos) > 1 and pos[1] != "-" else sys.stdin.read(), opts.get("id"),
              bool(opts.get("unread_input")))
        return rex.emit("sent")
    p = look(ctx.core.call, addr)
    if not p:
        raise rex.Fail(rex.NOT_FOUND, f"rex: {addr} is not waiting for an answer")
    if verb == "show":
        rex.emit(clean(title(p)))
        rex.emit()
        rex.emit(clean(p["text"]))
        if p["can_answer"]:
            rex.emit()
            rex.emit(clean("\n".join(f"{i}. {option}" for i, option in enumerate(p["options"], 1))))
        return
    if not p["can_answer"]:
        raise rex.Fail(rex.FAILED, f"rex: this prompt can only be answered in its pane. to go there: dactyl focus {addr}")
    if opts.get("id") and opts["id"] != p["id"]:
        raise rex.Fail(rex.FAILED, "rex: the prompt changed, so nothing was sent")
    if verb == "pick":
        if pos[1] not in [str(i) for i in range(1, len(p["options"]) + 1)]:
            raise rex.Fail(rex.USAGE, f"rex: pick a number from 1 to {len(p['options'])}")
        if pos[1] == p.get("own"):
            raise rex.Fail(rex.USAGE, f"rex: option {pos[1]} takes text: dactyl prompts reply {addr} TEXT")
        # a script may answer a question. permission is a person's to give
        if p["kind"] == "permission" and not confirm(rex, p, f"answer {pos[1]}. {clean(p['options'][int(pos[1]) - 1])}"):
            raise rex.Fail(rex.FAILED, "rex: nothing was sent")
        answer(rex, ctx, p, pos[1])
        return rex.emit("answered")
    if "yes" not in p:
        raise rex.Fail(rex.FAILED, f"rex: this prompt has no plain yes or no. to answer: dactyl prompts pick {addr} NUMBER")
    if not confirm(rex, p, verb):
        raise rex.Fail(rex.FAILED, "rex: nothing was sent")
    answer(rex, ctx, p, p["yes" if verb == "approve" else "no"])
    rex.emit("approved" if verb == "approve" else "denied")
