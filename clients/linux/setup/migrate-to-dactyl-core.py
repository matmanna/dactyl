#!/usr/bin/env python3
"""Recreate herdr-core's local spaces in a Dactyl window that runs on dactyl-core.

Terminals cannot move between cores, so each space is made again through the
window: same name, folder, tabs, tab names, splits and sidebar group. Every pane
starts as a plain shell in the folder the original was in. Nothing is started in
them, and herdr-core is only read (its saved layout file and `hc get`).

Safe to run again: spaces made by an earlier run are skipped while they exist.
What was running in each original pane goes to --notes, for restarting by hand.

--scrollback also copies each original terminal's history and screen into its
new pane: saved under <app home>/dactyl/scrollback/ and printed by the pane's
shell. Panes that are not an idle shell, or already hold a copy, are skipped.
"""
import argparse
import contextlib
import json
import os
import re
import select
import shlex
import subprocess
import sys
import time

from merge import save as save_json

# the guess in core/crates/dactyl-core/src/secrets.rs: keep the two and their test cases alike
NAMES = ("token", "secret", "passw", "passphrase", "credential", "apikey", "api-key", "api_key", "auth",
         "bearer", "private", "access-key", "access_key", "sshpass", "_pwd")
POINTERS = ("sock", "file", "path", "dir")
HEADERS = ("authorization", "proxy-authorization", "x-api-key", "x-auth-token", "api-key", "cookie")
PREFIXES = ("sk-", "sk_live_", "rk_live_", "ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_", "glpat-",
            "xoxb-", "xoxp-", "xoxa-", "xoxs-", "eyJ")
UUID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z")
REFERENCE = re.compile(r"\$(\(|\{*[A-Za-z0-9_]+\}*[\"';]*\Z)")
SHELLS = {"zsh", "bash", "sh", "fish", "nu", "dash"}


def literal(value, shell):
    return bool(value) and not (shell and REFERENCE.match(value.lstrip("\"'")))


def secret_name(name):
    name = name.lower()
    return not name.endswith(POINTERS) and (any(n in name for n in NAMES) or name in ("--pass", "--pwd"))


def key(word):
    word = word.strip("\"'")
    known = any(word.startswith(p) and len(word) >= len(p) + 16 for p in PREFIXES)
    aws = re.fullmatch(r"AKIA[A-Z0-9]{16}", word)
    opaque = (len(word) >= 32 and re.fullmatch(r"[A-Za-z0-9_+=-]+", word) and re.search(r"[A-Za-z]", word)
              and re.search(r"[0-9]", word) and not UUID.match(word[-36:]))
    return bool(known or aws or opaque or word.startswith("-----BEGIN"))


def header(words):
    name, colon, rest = words[0][0].partition(":")
    if not colon or name.lower() not in HEADERS:
        return False
    for word, shell in [(rest, words[0][1]), *words[1:]]:
        if word and word.lower() not in ("bearer", "basic", "token"):
            return literal(word, shell)
    return False


def option(program, word, following):
    def value(flag):
        if not word.startswith(flag):
            return None
        return word[len(flag):] or following

    if program in ("mysql", "mysqladmin", "mysqldump", "mysqlimport", "mariadb", "mariadb-dump"):
        return len(word) > 2 and word.startswith("-p")
    if program in ("sshpass", "login"):
        return value("-p") is not None
    if program == "redis-cli":
        return value("-a") is not None
    if program == "curl":
        login = value("-u")
        return ":" in ((value("--user") if login is None else login) or "")
    return False


def url(word):
    _, sep, rest = word.partition("://")
    if not sep:
        return False
    user, at, _ = re.split(r"[/?#]", rest, maxsplit=1)[0].rpartition("@")
    if at and (user.partition(":")[2] or key(user)):
        return True
    for pair in re.split(r"[?#&]", rest)[1:]:
        name, eq, value = pair.partition("=")
        if eq and value and (secret_name(name) or name in ("key", "sig", "signature") or key(value)):
            return True
    return False


def looks_secret(argv):
    words = []
    for arg in argv:
        shell = any(c.isspace() for c in arg)
        words += [(w, shell) for w in (p.strip("\"';") if shell else p for p in arg.split()) if w]
    programs = []
    for i, (word, shell) in enumerate(words):
        following, following_shell = words[i + 1] if i + 1 < len(words) else (None, False)
        name, eq, value = word.partition("=")
        valued = literal(value, shell) if eq else word.startswith("-") and literal(following, following_shell)
        bare = not eq or not value.strip("=")
        if (("://" not in word and valued and secret_name(name)) or url(word) or key(word if bare else value)
                or header(words[i:]) or any(option(p, word, following) for p in programs)):
            return True
        programs.append(re.split(r"[/\\]", word)[-1])
    return False


def write_private(path, mode, text):
    """what terminals printed or ran stays readable to this account only"""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | (os.O_APPEND if mode[0] == "a" else os.O_TRUNC), 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, mode) as f:
        f.write(text)


def state_home():
    return os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


class Window:
    def __init__(self, home):
        self.env = dict(os.environ, HERDR_APP_HOME=home)

    def call(self, *args):
        out = subprocess.run(["herdr-app", *args], env=self.env, capture_output=True, text=True)
        if out.returncode != 0:
            raise RuntimeError(f"herdr-app {' '.join(args[:2])} failed: {out.stdout.strip()} {out.stderr.strip()}")
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def do(self, command, **args):
        return self.call("do", command, json.dumps(args))

    def spaces(self):
        return self.call("ls")["spaces"]

    def panes_of(self, tab_id):
        for _ in range(20):
            for space in self.spaces():
                for tab in space["tabs"]:
                    if tab["id"] == tab_id:
                        return [t["pane"] for t in tab["terminals"]]
            time.sleep(0.25)
        raise RuntimeError(f"tab {tab_id} did not appear")


def original_terminals(path):
    """address -> record, from a saved file of `hc get --json` lines or from hc itself"""
    if path:
        with open(path) as f:
            return {t["address"]: t for t in (json.loads(line) for line in f if line.strip())}
    return None


def terminal_record(address, saved):
    if saved is not None:
        return saved.get(address)
    out = subprocess.run(["hc", "get", address, "--json"], capture_output=True, text=True)
    return json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None


def leaves(node):
    if node.get("type") == "block":
        return [node]
    return [leaf for child in node.get("children", []) for leaf in leaves(child)]


def pane_folder(leaf, saved, fallback):
    address = (leaf.get("content") or {}).get("terminal")
    rec = terminal_record(address, saved) if address else None
    if not rec:
        return fallback, None
    folder = (rec.get("foreground") or {}).get("cwd") or rec.get("cwd") or fallback
    if not os.path.isdir(folder):
        folder = fallback
    return folder, rec


def build_splits(win, node, pane):
    """Split `pane` into the shape of `node`. Returns [(original leaf, new pane id)]."""
    if node.get("type") == "block":
        return [(node, pane)]
    direction = "down" if node["type"] == "column" else "right"
    firsts = [pane]
    for _ in node["children"][1:]:
        firsts.append(win.do("pane.split", direction=direction, pane=firsts[-1])["pane"])
    made = []
    for child, first in zip(node["children"], firsts):
        made += build_splits(win, child, first)
    return made


CLEAR = re.compile(rb"\x1b\[H\x1b\[2J|\x1b\[\?1049h")
CONTROL = re.compile(
    rb"\x1b\[[0-9;:<=>?!]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][0-9A-Za-z]"
    rb"|\x1b[^\[\]()]|[\x00-\x08\x0b\x0c\x0e-\x1a\x1c-\x1f\x7f]"
)
COLOR = re.compile(rb"\x1b\[[0-9;:]*m")


def bare(row):
    return COLOR.sub(b"", row)


def painted_rows(raw):
    rows = []
    for part in CLEAR.split(raw):
        kept = CONTROL.sub(lambda m: m.group(0) if COLOR.fullmatch(m.group(0)) else b"", part)
        lines = [line.rstrip(b"\r") for line in kept.split(b"\n")]
        while lines and not bare(lines[-1]).strip():
            lines.pop()
        while lines and not bare(lines[0]).strip():
            lines.pop(0)
        if lines:
            rows += lines + [b"\x1b[0m"]
    return rows


def join_wrapped(rows, plain):
    plain = [line.rstrip() for line in plain if line.strip() and not line.startswith(b"[hc] ")]
    out, i, j = [], 0, 0
    while i < len(rows):
        text = bare(rows[i])
        ahead = range(j, min(j + 4, len(plain)))
        k = next((k for k in ahead if text.strip() and plain[k].startswith(text.rstrip())), None)
        if k is None:
            out.append(rows[i])
            i += 1
            continue
        joined, n = text, i + 1
        while joined.rstrip() != plain[k] and n < len(rows) and plain[k].startswith(joined):
            joined += bare(rows[n])
            n += 1
        if joined.rstrip() == plain[k]:
            out.append(b"".join(rows[i:n]))
            i, j = n, k + 1
        else:
            out.append(rows[i])
            i += 1
    return out


def read_until_quiet(fd, quiet=2, longest=30, most=64 << 20):
    raw = b""
    end = time.monotonic() + longest
    while len(raw) < most and time.monotonic() < end and select.select([fd], [], [], quiet)[0]:
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        raw += chunk
    return raw


def capture(address):
    """One original terminal as replayable bytes, read without typing into it."""
    # the observer does not end on its own when its input is a closed pipe: stop it once it goes quiet,
    # or after a while when a program in it never stops drawing
    watch = subprocess.Popen(
        ["hc", "attach", address, "--observe", "--history", "200000"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    raw = read_until_quiet(watch.stdout.fileno())
    watch.terminate()
    watch.wait()
    full_screen = b"\x1b[?1049h" in raw
    # hc read with --lines scrolls a full-screen program to read it, so only its screen is read
    lines = [] if full_screen or not raw else ["--lines", "200000"]
    plain = subprocess.run(["hc", "read", address, *lines], capture_output=True).stdout.split(b"\n")
    if raw:
        rows = painted_rows(raw)
        if not full_screen:
            rows = join_wrapped(rows, plain)
    else:
        rows = [line for line in plain if not line.startswith(b"[hc] ")]
        while rows and not rows[-1].strip():
            rows.pop()
    return rows


def carry_scrollback(win, spaces, mapping, dactyl_dir, core):
    keep = os.path.join(dactyl_dir, "scrollback")
    os.makedirs(keep, exist_ok=True)
    os.chmod(keep, 0o700)
    shown = {
        t["pane"]: t["terminal"] for s in win.spaces() for tab in s["tabs"] for t in tab["terminals"]
    }
    for space in spaces:
        for tab in space["tabs"]:
            for leaf in leaves(tab["root"]):
                old = (leaf.get("content") or {}).get("terminal")
                new = shown.get(mapping["panes"].get(leaf["id"]))
                if not old or not new:
                    continue
                mark = f"(above: carried over from herdr-core {old}, "
                got = subprocess.run([core, "get", new, "--json"], capture_output=True, text=True)
                rec = json.loads(got.stdout) if got.returncode == 0 and got.stdout.strip() else {}
                front = rec.get("foreground") or {}
                if front.get("pid") != rec.get("pid") or front.get("name") not in SHELLS:
                    print(f"skip   {old} -> {new}: the new pane is not an idle shell")
                    continue
                had = subprocess.run([core, "read", new, "--lines", "200000"], capture_output=True, text=True).stdout
                if mark in had:
                    print(f"skip   {old} -> {new}: already carried")
                    continue
                rows = capture(old)
                path = os.path.join(keep, f"{old}.txt")
                footer = f"\x1b[2m{mark}{time.strftime('%Y-%m-%d')})\x1b[0m\n".encode()
                write_private(path, "wb", b"\n".join(rows) + b"\x1b[0m\n" + footer)
                subprocess.run([core, "send", new, f" cat {shlex.quote(path)}"], capture_output=True)
                print(f"carried {old} -> {new}: {len(rows)} lines")


def describe(rec):
    if not rec:
        return "original terminal not found"
    fg = rec.get("foreground") or {}
    words = fg.get("argv") or []
    name = fg.get("name") or ""
    if not words or (name in SHELLS and len(words) == 1):
        return "a shell, nothing running"
    if looks_secret(words):
        return f"`{name}` (arguments left out: they look like they carry a secret)"
    return f"`{shlex.join(words)}`"


def recreate(win, space, saved, mapping, map_path, notes):
    old = space["id"]
    title = space.get("name") or "(unnamed)"
    folder = space.get("folder") or os.path.expanduser("~")
    tabs = space["tabs"]
    first_folder, _ = pane_folder(leaves(tabs[0]["root"])[0], saved, folder)
    extra_first = first_folder != folder

    new_args = {"folder": folder, "focus": False}
    if space.get("name"):
        new_args["name"] = space["name"]
    if not extra_first and tabs[0].get("name"):
        new_args["tab"] = tabs[0]["name"]
    made = win.do("space.new", **new_args)
    new_space, starter_tab = made["space"], made["tab"]
    # saved once all of it is there: a run that is cut short must not leave a half that counts as finished
    mapping["spaces"][old] = new_space

    notes.append(f"\n## {title}\n")
    for i, tab in enumerate(tabs):
        tab_leaves = leaves(tab["root"])
        tab_folder, _ = pane_folder(tab_leaves[0], saved, folder)
        if i == 0 and not extra_first:
            new_tab = starter_tab
        else:
            tab_args = {"space": new_space, "folder": tab_folder, "focus": False}
            if tab.get("name"):
                tab_args["name"] = tab["name"]
            new_tab = win.do("tab.new", **tab_args)["tab"]
        mapping["tabs"][tab["id"]] = new_tab
        first_pane = win.panes_of(new_tab)[0]
        pairs = build_splits(win, tab["root"], first_pane)
        label = tab.get("name") or str(i + 1)
        for n, (leaf, pane) in enumerate(pairs, 1):
            mapping["panes"][leaf["id"]] = pane
            leaf_folder, rec = pane_folder(leaf, saved, folder)
            where = f"tab `{label}`" + (f", pane {n} of {len(pairs)}" if len(pairs) > 1 else "")
            line = f"- {where}, in `{leaf_folder}`: {describe(rec)}"
            if leaf_folder != tab_folder:
                line += f" (the new pane opened in `{tab_folder}`: a split cannot be given its own folder)"
            if (leaf.get("content") or {}).get("mod"):
                line += " (the original was a mod pane; a shell was made in its place)"
            notes.append(line)
    if extra_first:
        win.do("tab.close", id=starter_tab, confirmed=True)
    save_json(map_path, mapping)
    print(f"made   {title}: {len(tabs)} tabs -> {new_space}")
    return [mapping["panes"][leaf["id"]] for tab in tabs for leaf in leaves(tab["root"])]


def told_to_stop(args):
    if not args.stop_file or not os.path.exists(args.stop_file):
        return False
    with open(args.stop_file) as f:
        return f.read().strip() == args.run


def note(path, made=None, more=0):
    """the record of a copy, kept as it goes so one that is cut short can still be taken back"""
    if not path:
        return
    record = load_json(path, {})
    record["total"] = record.get("total", 0) + more
    if made:
        record.setdefault("sessions", []).append(made)
    save_json(path, record)


def typed(pid):
    """how much a process has read, which grows with anything typed into its shell. None where that is not told"""
    try:
        with open(os.path.join(os.environ.get("DACTYL_PROC") or "/proc", str(pid), "io")) as f:
            return next(int(line.split()[1]) for line in f if line.startswith("rchar:"))
    except (OSError, ValueError, StopIteration, IndexError):
        return None


def born(pid):
    """when a process started, and in which run of the computer: a number is given out again"""
    proc = os.environ.get("DACTYL_PROC") or "/proc"
    try:
        with open(os.path.join(proc, str(pid), "stat")) as f, open(os.path.join(proc, "sys/kernel/random/boot_id")) as boot:
            return f"{boot.read().strip()} {f.read().rpartition(')')[2].split()[19]}"
    except (OSError, IndexError):
        return None


def asked(core, *args):
    try:
        out = subprocess.run([core, *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout if out.returncode == 0 else ""


def shells_at_rest(core, terminals, longest=5):
    """{terminal: its shell and what that has read, once it shows a prompt and reads no more, else None}"""
    out, last, end = dict.fromkeys(terminals), {}, time.monotonic() + longest
    if not os.path.isdir(os.environ.get("DACTYL_PROC") or "/proc"):
        return out
    while time.monotonic() < end and not all(out.values()):
        for t in [t for t in terminals if not out[t]]:
            try:
                rec = json.loads(asked(core, "get", t, "--json"))
                pid, front = rec["pid"], rec["foreground"]["pid"]
            except (ValueError, KeyError, TypeError):
                continue
            now = {"pid": pid, "read": typed(pid), "born": born(pid)}
            # its rc files may still run something
            if front == pid and now["read"] is not None and now == last.get(t) and asked(core, "read", t).strip():
                out[t] = now
            last[t] = now
        time.sleep(0.2)
    return out


def doc_spaces(path):
    try:
        return load_json(path, {})["herdr-app"]["value"]["spaces"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def as_made(win, args, space_id, panes):
    """one session as the copy left it: remove only takes one that still is exactly this"""
    # the file is written a moment after the window changes
    for _ in range(30):
        spaces = doc_spaces(args.docs)
        doc = next((s for s in spaces if s.get("id") == space_id), None)
        if doc and set(panes) == {leaf.get("id") for tab in doc["tabs"] for leaf in leaves(tab["root"])}:
            break
        doc = None
        time.sleep(0.1)
    terminals = [leaf["content"]["terminal"] for tab in (doc or {}).get("tabs", []) for leaf in leaves(tab["root"])
                 if (leaf.get("content") or {}).get("terminal")]
    rest = shells_at_rest(args.core, terminals)
    # one the person is looking at may have been typed into already
    try:
        looking = any(s["id"] == space_id and s.get("active") for s in win.spaces())
    except (RuntimeError, ValueError, KeyError):
        looking = True
    if looking:
        rest = dict.fromkeys(rest)
    return {"run": args.run, "space": space_id, "doc": doc, "group": None, "order": [s.get("id") for s in spaces], "terminals": rest}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--home", default=os.environ.get("DACTYL_APP_HOME") or os.path.expanduser("~/.herdr-app-dactyl"))
    ap.add_argument("--layout", help="herdr-core docs.json to read (default: the live one)")
    ap.add_argument("--terminals", help="file of `hc get --json` lines to read instead of asking hc")
    ap.add_argument("--notes", help="write what was running in each original pane to this markdown file")
    ap.add_argument("--scrollback", action="store_true", help="copy each original's history and screen into its new pane")
    ap.add_argument("--core", default="dcore", help="the dactyl-core command (default: dcore)")
    ap.add_argument("--pace", type=float, default=0, help="seconds to wait for each terminal made, so the window keeps up")
    ap.add_argument("--keep-order", action="store_true", help="leave the new sessions after the ones that are there")
    ap.add_argument("--record", help="add each session made to this json file")
    ap.add_argument("--stop-file", help="stop before the next session once this file holds --run")
    ap.add_argument("--run", default="")
    ap.add_argument("--docs", help="the core's docs.json, read for what each session recorded looks like")
    args = ap.parse_args()

    layout_path = args.layout or os.path.join(
        state_home(), "herdr-core", os.environ.get("HC_SESSION") or "default", "docs.json"
    )
    source = load_json(layout_path)
    if not source or "herdr-app" not in source:
        sys.exit(f"no herdr-app layout in {layout_path}")
    spaces = source["herdr-app"]["value"]["spaces"]
    saved = original_terminals(args.terminals)

    win = Window(args.home)
    shown = win.spaces()
    source_ids = {s["id"] for s in spaces}
    if any(s["id"] in source_ids for s in shown):
        sys.exit("this window already shows herdr-core's spaces, so it runs on herdr-core. nothing done.")

    dactyl_dir = os.path.join(args.home, "dactyl")
    os.makedirs(dactyl_dir, exist_ok=True)
    map_path = os.path.join(dactyl_dir, "migrated-from-herdr-core.json")
    mapping = load_json(map_path, {"spaces": {}, "tabs": {}, "panes": {}})
    # a session gets its group once, so one that was moved to another group stays there
    grouped = mapping.setdefault("grouped", list(mapping["spaces"].values()))
    live = {s["id"] for s in shown}

    notes, failed, made = [], 0, []
    note(args.record, more=sum(mapping["spaces"].get(s["id"]) not in live for s in spaces))
    for space in spaces:
        title = space.get("name") or "(unnamed)"
        if mapping["spaces"].get(space["id"]) in live:
            print(f"skip   {title}: already recreated")
            continue
        if told_to_stop(args):
            print("stopped")
            break
        mapping["spaces"].pop(space["id"], None)
        try:
            panes = recreate(win, space, saved, mapping, map_path, notes)
            made.append(mapping["spaces"][space["id"]])
            start = time.monotonic()
            if args.record:
                note(args.record, as_made(win, args, made[-1], panes))
            time.sleep(max(0, args.pace * len(panes) - (time.monotonic() - start)))
        except (RuntimeError, KeyError, IndexError, ValueError) as e:
            failed += 1
            half = mapping["spaces"].pop(space["id"], None)
            save_json(map_path, mapping)
            if half:
                # left as it is, a second run would take it for finished
                with contextlib.suppress(RuntimeError, ValueError):
                    win.do("space.close", id=half, confirmed=True)
            print(f"failed {title}: {e}", file=sys.stderr)

    for index, space_id in enumerate([] if args.keep_order else made, 1):
        now = [s["id"] for s in win.spaces() if not s.get("machine")]
        if space_id in now and now.index(space_id) != index - 1:
            win.do("space.move", id=space_id, index=index)
    if args.record and made and not args.keep_order:
        time.sleep(0.3)
        record, order = load_json(args.record, {}), [s.get("id") for s in doc_spaces(args.docs)]
        for session in record.get("sessions", []):
            if session["space"] in made:
                session["order"] = order
        save_json(args.record, record)

    groups_path = os.path.join(dactyl_dir, "groups.json")
    groups = load_json(groups_path)
    if groups:
        keep = os.path.join(dactyl_dir, "groups.herdr-core.json")
        if not os.path.exists(keep):
            save_json(keep, groups)
        herdr_of = load_json(keep, groups).get("of", {})
        of = {k: v for k, v in groups.get("of", {}).items() if k not in source_ids}
        given = {}
        for old, new in mapping["spaces"].items():
            if old in herdr_of and new not in grouped:
                of[new] = given[new] = herdr_of[old]
        groups["of"] = of
        groups["at"] = int(time.time() * 1000)
        save_json(groups_path, groups)
        mapping["grouped"] = list(mapping["spaces"].values())
        save_json(map_path, mapping)
        for mod in ("dactyl-studio-sidebar", "dactyl-menu"):
            main_js = os.path.join(args.home, "mods", mod, "main.js")
            if os.path.exists(main_js):
                os.utime(main_js)
        if args.record:
            record = load_json(args.record, {})
            for session in record.get("sessions", []):
                session["group"] = given.get(session["space"], session["group"])
            save_json(args.record, record)
        print(f"groups {len(of)} spaces mapped in {groups_path}")

    if args.scrollback:
        carry_scrollback(win, spaces, mapping, dactyl_dir, args.core)

    if args.notes and notes:
        head = [
            "# what was running in the original panes",
            "",
            "_read from herdr-core when the spaces were recreated in dactyl-core_",
            "",
            "- nothing below was started again. the originals still run in herdr-core",
            "- close an original before starting the same agent conversation here: one conversation resumed in two places can be corrupted",
            "- each new pane is a shell in the folder listed",
        ]
        mode = "a" if os.path.exists(args.notes) else "w"
        write_private(args.notes, mode, "\n".join((head if mode == "w" else []) + notes) + "\n")
        print(f"notes  {args.notes}")
    if failed:
        sys.exit(f"{failed} of {len(spaces)} spaces were not recreated")


if __name__ == "__main__":
    main()
