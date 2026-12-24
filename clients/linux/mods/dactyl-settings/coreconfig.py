#!/usr/bin/env python3
"""reads and edits dactyl-core's config.toml, keeping comments and unknown keys"""
import copy
import json
import os
import sys
import tempfile

try:
    import tomllib
except ImportError:
    tomllib = None

MARK = "# added by dactyl settings: nothing starts again after a restart"
NEVER = {"match": ["*"], "action": "never"}


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "dactyl-core", "config.toml")


def read(file):
    try:
        with open(file, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def statements(text):
    """the file as chunks that each parse on their own: a comment, a blank line, a table header or one key"""
    out, chunk = [], ""
    for line in text.splitlines(keepends=True):
        chunk += line
        try:
            tomllib.loads(chunk)
        except tomllib.TOMLDecodeError:
            continue
        out.append(chunk)
        chunk = ""
    if chunk:
        raise ValueError("could not split the file")
    return out


def is_header(s):
    return s.lstrip().startswith("[")


def is_key(s):
    return bool(s.strip()) and not s.lstrip().startswith("#") and not is_header(s)


def key_of(s):
    return next(iter(tomllib.loads(s)), None)


def comment_of(s):
    body = s.rstrip("\r\n")
    for i, c in enumerate(body):
        if c == "#":
            try:
                if tomllib.loads(body[:i]) == tomllib.loads(body):
                    return "  " + body[i:]
            except tomllib.TOMLDecodeError:
                pass
    return ""


def set_key(parts, key, value, eol):
    end = next((i for i, s in enumerate(parts) if is_header(s)), len(parts))
    at = next((i for i in range(end) if is_key(parts[i]) and key_of(parts[i]) == key), None)
    if value is None:
        if at is not None:
            del parts[at]
        return
    # json strings, numbers, booleans and arrays of them are also toml
    line = f"{key} = {json.dumps(value, ensure_ascii=False)}"
    if at is not None:
        parts[at] = line + comment_of(parts[at]) + eol
        return
    keys = [i for i in range(end) if is_key(parts[i])]
    if keys:
        at = keys[-1] + 1
    else:
        at = 0
        while at < end and parts[at].lstrip().startswith("#"):
            at += 1
    if at and not parts[at - 1].endswith("\n"):
        parts[at - 1] += eol
    parts.insert(at, line + eol)


def set_relaunch(parts, data, on, eol):
    rules = data.get("resume", {}).get("rule", [])
    stopped = bool(rules) and stops_all(rules[0])
    if on == (not stopped):
        return
    first = next((i for i, s in enumerate(parts) if is_header(s) and s.split("#")[0].strip() == "[[resume.rule]]"), None)
    if not on:
        block = [MARK + eol, "[[resume.rule]]" + eol, 'match = ["*"]' + eol, 'action = "never"' + eol, eol]
        if first is None:
            if parts and not parts[-1].endswith("\n"):
                parts[-1] += eol
            parts.extend([eol] + block[:-1])
        else:
            parts[first:first] = block
        return
    if first is None:
        raise ValueError("the rule that stops restarts is not written as [[resume.rule]]")
    end = first + 1
    last = first
    while end < len(parts) and not is_header(parts[end]):
        if is_key(parts[end]):
            last = end
        end += 1
    stop = last + 1
    if stop < len(parts) and not parts[stop].strip():
        stop += 1
    start = first - 1 if first and parts[first - 1].strip() == MARK else first
    del parts[start:stop]


def stops_all(rule):
    return rule.get("match") == ["*"] and rule.get("action") in ("never", "deny")


def expected(data, key, value):
    out = copy.deepcopy(data)
    if key != "relaunch":
        if value is None:
            out.pop(key, None)
        else:
            out[key] = value
        return out
    rules = out.get("resume", {}).get("rule", [])
    stopped = bool(rules) and stops_all(rules[0])
    if value == (not stopped):
        return out
    if value:
        del rules[0]
        if not rules:
            del out["resume"]["rule"]
            if not out["resume"]:
                del out["resume"]
    else:
        out.setdefault("resume", {})["rule"] = [dict(NEVER)] + rules
    return out


def edit(text, key, value):
    data = tomllib.loads(text)
    parts = statements(text)
    eol = "\r\n" if "\r\n" in text else "\n"
    if key == "relaunch":
        set_relaunch(parts, data, value, eol)
    else:
        set_key(parts, key, value, eol)
    out = "".join(parts)
    if tomllib.loads(out) != expected(data, key, value):
        raise ValueError("this file is laid out in a way settings cannot change safely")
    return out


def write(file, text):
    # a linked file keeps its link
    real = os.path.realpath(file)
    os.makedirs(os.path.dirname(real), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".config.toml.", dir=os.path.dirname(real))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, os.stat(real).st_mode & 0o7777 if os.path.exists(real) else 0o644)
        os.replace(tmp, real)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def report(file):
    text = read(file)
    out = {"path": file, "exists": text is not None}
    if tomllib is None:
        return out
    try:
        data = tomllib.loads(text or "")
    except tomllib.TOMLDecodeError as e:
        return {**out, "error": str(e)}
    rules = data.get("resume", {}).get("rule", [])
    return {**out, "editable": True, "history_mb": data.get("history_mb"), "restore_screen": data.get("restore_screen"),
            "shell": data.get("shell"), "relaunch": not (rules and stops_all(rules[0]))}


def main(args):
    file = path()
    if args[0] == "set":
        if tomllib is None:
            sys.exit("needs python 3.11 or newer")
        key, value = args[1], json.loads(args[2])
        if key not in ("history_mb", "restore_screen", "shell", "relaunch"):
            sys.exit(f"unknown setting {key}")
        text = read(file)
        try:
            out = edit(text or "", key, value)
        except tomllib.TOMLDecodeError as e:
            sys.exit(f"config.toml has errors, so nothing was saved: {e}")
        except ValueError as e:
            sys.exit(f"Nothing was saved: {e}")
        if out != (text or ""):
            write(file, out)
    print(json.dumps(report(file)))


if __name__ == "__main__":
    main(sys.argv[1:])
