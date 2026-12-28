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

TITLES = ("Bash command", "Create file", "Edit file")
FOOT = "tab to amend \u00b7 esc to cancel"
OPTION = re.compile(r" (?:\u276f| ) (\d)\. (.+)")
QUESTION_FOOT = re.compile("\u2191/\u2193 to navigate \u00b7 (?:\u2190/\u2192 to switch \u00b7 )?enter to (select|submit)"
                           "(?: \u00b7 ctrl\\+g to edit in .+)? \u00b7 esc to cancel")
CHOICE = re.compile(r"  (\u276f| ) (\d)\. (.+)")
PLAN_FOOT = re.compile("ctrl\\+g to edit in .+ \u00b7 esc to cancel")
PLAN_CHOICE = re.compile(r"   (\u276f| ) (\d)\. (.+)")
OWN = {"question": "Type something else", "plan": "Tell Claude what to change"}
# seconds to wait for a person who is typing in the pane
PATIENCE = 12
READY = ("done", "idle", "error")
RUNNERS = re.compile(r"(node|bun|deno|python[\d.]*|sh|bash|env)")
AGENTS = {"aider", "amp", "bob", "claude", "codex", "copilot", "crush", "droid", "gemini", "goose", "kimi", "opencode", "pi", "qwen"}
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
    return "\n".join(asked), [(label, "" if str(i) == own else " ".join(more)) for i, (label, more) in enumerate(options, 1)], own, writes


def offered(options):
    return [f"{label}: {more}" if more else label for label, more in options]


def tag(since, *parts):
    """names one state of one terminal. clients/linux/shared/dactyl-prompt.js makes the same one"""
    return f"{since}-{zlib.crc32(chr(10).join(parts).encode()):08x}"


def runs_agent(rec):
    argv = (rec.get("foreground") or {}).get("argv") or rec.get("argv") or []
    return any(os.path.basename(a) in AGENTS for a in argv[:2])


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


def in_front(rec):
    """whether the agent that reported still runs in the front of its terminal. core looks twice a second and a shell
    would run the text as a command, so this asks the system"""
    try:
        listed = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "pgid=", "-o", "tpgid=", "-o", "args="],
                                capture_output=True, text=True, errors="replace", timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    rows = [r for line in listed.split("\n") if len(r := line.split(None, 3)) == 4]
    front = next((r[2] for r in rows if r[0] == str(rec.get("pid"))), None)
    app = (rec.get("status") or {}).get("app") or ""
    for words in (r[3].split() for r in rows if r[1] == front):
        names = [os.path.basename(w) for w in words[:2]]
        name = names[1] if len(names) > 1 and RUNNERS.fullmatch(names[0]) else names[0]
        if name in AGENTS or app and (app == name or app.startswith(name + "-")):
            return True
    return False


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


def answer_question(rex, ctx, p, text):
    """choose the option that takes text, type there, see the text in the same question, then press enter.
    each step looks first: on another prompt a key could say yes"""
    address = p["terminal"]

    def written(call):
        """what is on the option that takes text while the cursor is there, or None"""
        found = parse_question(call("terminal.read", {"terminal": address, "lines": 0, "unwrap": False})["text"])
        if found and found[3] and found[0] == p["text"] and offered(found[1])[:-1] == p["options"][:-1]:
            return found[1][-1][0]
        return None

    def choose(call):
        now = look(call, address)
        if not now or now.get("id") != p["id"]:
            raise rex.Fail(rex.FAILED, "rex: the question changed, so nothing was sent")
        return p["own"].encode()

    def paste(call):
        if not until(lambda: written(call) in OWN.values(), 3):
            raise rex.Fail(rex.FAILED, "rex: the question changed, so the text was not sent")
        return f"\x1b[200~{text}\x1b[201~".encode()

    def enter(call):
        if not until(lambda: written(call) not in (None, *OWN.values()), 3):
            raise rex.Fail(rex.FAILED, "rex: the text did not show up in the question, so enter was not pressed. go to its pane")
        return b"\r"

    for step in (choose, paste, enter):
        rex.raw_input(ctx, address, step)
    if not until(lambda: written(ctx.core.call) is None, 5):
        raise rex.Fail(rex.FAILED, "rex: the text was typed, but the question is still there. go to its pane")


def reply(rex, ctx, address, text, ident):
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
    if ("\n" in text or p) and not any(m["mode"] == 2004 and m["on"] for m in call("terminal.modes", {"terminal": address})["modes"]):
        raise rex.Fail(rex.FAILED, "rex: this program takes one line at a time, so nothing was sent")
    if p:
        return answer_question(rex, ctx, p, text)
    link = rex.Core(ctx)
    try:
        # core refuses this when the program began to wait for a person
        link.call("terminal.send", {"terminal": address, "text": text}, limit=PATIENCE)
    except rex.Fail as e:
        if "timed out" in e.message:
            raise rex.Fail(rex.FAILED, "rex: someone typed in its pane and did not send it. look there before you send again")
        if "is blocked" in e.message:
            raise rex.Fail(rex.FAILED, "rex: a prompt opened, so nothing was sent")
        raise
    finally:
        link.close()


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
        reply(rex, ctx, addr, pos[1] if len(pos) > 1 and pos[1] != "-" else sys.stdin.read(), opts.get("id"))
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
