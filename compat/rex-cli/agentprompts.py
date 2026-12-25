"""dactyl prompts: agents that wait for permission, and a person's answer to one of them"""

import hashlib
import json
import os
import re
import secrets
import sys
import time

TITLES = ("Bash command", "Create file", "Edit file")
FOOT = "tab to amend \u00b7 esc to cancel"
OPTION = re.compile(r" (?:\u276f| ) (\d)\. (.+)")
AGENTS = {"aider", "amp", "bob", "claude", "codex", "copilot", "crush", "droid", "gemini", "goose", "kimi", "opencode", "pi", "qwen"}
# what these agents show while they wait for permission. none of the last four tells the terminal
SIGNS = (("esc to cancel", "1. Yes"), ("Press enter to confirm or esc to cancel",), ("Allow once", "Reject"),
         ("Allow for Session", "Deny"), ("Approve Once",))


def parse(screen):
    """(what is asked, the key for yes, the key for no) of claude code's permission dialog, or None unless all of it shows"""
    lines = [line.rstrip() for line in screen.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    if not lines or lines.pop().strip() != FOOT:
        return None
    first = next((i for i in range(len(lines) - 1, -1, -1) if (m := OPTION.fullmatch(lines[i])) and m[1] == "1"), None)
    top = next((i for i in range((first or 0) - 1, -1, -1) if re.fullmatch("\u2500{20,}", lines[i])), None)
    if top is None:
        return None
    options = []
    for line in filter(None, lines[first:]):
        found = OPTION.fullmatch(line)
        if found and int(found[1]) == len(options) + 1:
            options.append(found[2])
        elif not line.startswith("      "):
            return None
    asked = lines[top + 1:first]
    while asked and not asked[-1]:
        asked.pop()
    dashes = [line for line in asked if re.fullmatch("\u254c+", line)]
    if (options[0] != "Yes" or options[-1] != "No" or options.count("No") != 1
            or len(dashes) != 2 or any(len(d) != len(lines[top]) for d in dashes)
            or asked[0].strip() not in TITLES or not asked[-1].startswith(" Do you want to ")
            or any("cannot be shown in full" in line for line in asked)
            or not all(line.isprintable() for line in asked)):
        return None
    return "\n".join("" if line in dashes else line[1:] for line in asked), "1", str(len(options))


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
    got = {"terminal": rec["address"], "name": rec.get("name"), "agent": said.get("app") or None,
           "kind": said.get("kind"), "says": said.get("msg") or None, "folder": rec.get("cwd"),
           "since_ms": rec.get("status_ms"), "can_answer": False}
    found = None
    # another machine is a slow line: the screen could change before the key gets there
    if "/" not in rec["address"] and rec.get("status") and said.get("app") == "claude-code" and said.get("kind") == "permission":
        found = parse(screen)
    if not found:
        return {**got, "text": "\n".join([line for line in screen.split("\n") if line.strip()][-24:])}
    text, yes, no = found
    ident = hashlib.sha256(json.dumps([facts, text], sort_keys=True).encode()).hexdigest()[:16]
    return {**got, "can_answer": True, "id": ident, "text": text, "yes": yes, "no": no}


def waiting(call, records):
    """every prompt in these terminals"""
    out = []
    for rec in records:
        if rec.get("state") == "live" and (report(rec) or not rec.get("status") and runs_agent(rec)):
            found = look(call, rec["address"])
            if found:
                out.append(found)
    return out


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


def answer(rex, ctx, p, yes):
    """press the key for this exact prompt, or raise when another one, or none, is on the screen"""
    def key(call):
        now = look(call, p["terminal"])
        if not now or now.get("id") != p["id"]:
            raise rex.Fail(rex.FAILED, "rex: the prompt changed, so nothing was sent")
        return now["yes" if yes else "no"].encode()

    rex.raw_input(ctx, p["terminal"], key)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        now = look(ctx.core.call, p["terminal"])
        if not now or now.get("id") != p["id"]:
            return
        time.sleep(0.1)
    raise rex.Fail(rex.FAILED, "rex: the answer was sent, but the prompt is still there. go to its pane")


def command(rex, verb, ctx, opts, pos):
    if verb == "ls":
        found = waiting(ctx.core.call, ctx.core.call("terminal.list", {}).get("terminals", []))
        if opts.get("json"):
            return rex.emit_json({"prompts": [{k: v for k, v in p.items() if k not in ("yes", "no")} for p in found]})
        if not found:
            return rex.emit("no agent is waiting")
        return rex.table(["TERMINAL", "NAME", "WAITS FOR", "ANSWER HERE"],
                         [[p["terminal"], p["name"] or "-", clean(p["says"] or p["kind"] or "input")[:70],
                           "yes" if p["can_answer"] else "no"] for p in found])
    if len(pos) != 1:
        raise rex.Fail(rex.USAGE, f"rex: prompts {verb} takes one TERMINAL")
    addr = rex.pick_block(ctx, {}, pos[0])["addr"]
    p = look(ctx.core.call, addr)
    if not p:
        raise rex.Fail(rex.NOT_FOUND, f"rex: {addr} is not waiting for an answer")
    if verb == "show":
        rex.emit(clean(title(p)))
        rex.emit()
        return rex.emit(clean(p["text"]))
    if not p["can_answer"]:
        raise rex.Fail(rex.FAILED, f"rex: this prompt can only be answered in its pane. to go there: dactyl focus {addr}")
    if not confirm(rex, p, verb):
        raise rex.Fail(rex.FAILED, "rex: nothing was sent")
    answer(rex, ctx, p, verb == "approve")
    rex.emit("approved" if verb == "approve" else "denied")
