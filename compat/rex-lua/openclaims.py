"""opens files in the block types that claim them, for session.open_items"""
import json
import mimetypes
import os
import subprocess
import sys
import time

import blockapi
import plugins

CLI = os.path.join(plugins.HERE, "..", "rex-cli", "rex")
READY, ANSWER = 20.0, 30.0
SNIFF = 4096
RANKS = {"default": 0, "fallback": 2}
HANDLERS = "open.handlers."
SIDES = {"horizontal": "right", "vertical": "below"}


def mime_of(path):
    if os.path.isdir(path):
        return "inode/directory"
    # the lists of macos do not have it
    found = mimetypes.guess_type(path)[0] or ("text/markdown" if path.lower().endswith((".md", ".markdown")) else None)
    if found:
        return found
    try:
        with open(path, "rb") as f:
            start = f.read(SNIFF)
    except OSError:
        return "application/octet-stream"
    if b"\0" in start:
        return "application/octet-stream"
    try:
        start.decode()
    except UnicodeDecodeError as e:
        # a character cut by the end of what was read is still text
        if e.start < len(start) - 3:
            return "application/octet-stream"
    return "text/plain"


def item_of(path):
    path = os.path.abspath(path)
    return {"kind": "file", "name": os.path.basename(path) or path, "mime": mime_of(path), "path": path,
            "size": os.path.getsize(path)}


def fits(mime, pattern):
    """2 for the type itself, 1 for its family, 0 for any type, None when it does not fit"""
    pattern = str(pattern).lower()
    if pattern == mime:
        return 2
    if pattern.endswith("/*") and mime.startswith(pattern[:-1]):
        return 1
    return 0 if pattern in ("*", "*/*") else None


def handlers(found, mime):
    """the block types that rex.set("open.handlers.TYPE", FLAVOR) names for that type, the closest type first"""
    keys = {}
    for entry in found["settings"]:
        key = str(entry.get("key"))
        close = fits(mime, key[len(HANDLERS):]) if key.startswith(HANDLERS) else None
        if close is not None:
            keys[key] = (-close, entry.get("value"))
    return [value for _, value in sorted(keys.values(), key=lambda k: k[0]) if isinstance(value, str)]


def claims(found, mime):
    """[(flavor, takes many)] for that type: what the settings name, then default claims, then the closest type.
    among equals the plugin named first in the configuration file wins"""
    out, offered = [], plugins.flavors(found)
    for place, flavor in enumerate(handlers(found, mime)):
        if flavor in offered:
            many = any(c.get("many") is True for c in offered[flavor][1].get("open") or [])
            out.append((-1, place, len(out), flavor, many))
    for flavor, (_, entry) in offered.items():
        for claim in entry.get("open") or []:
            types = claim.get("types") if isinstance(claim.get("types"), list) else []
            close = [n for n in (fits(mime, t) for t in types) if n is not None]
            if close:
                out.append((RANKS.get(claim.get("rank"), 1), -max(close), len(out), flavor, claim.get("many") is True))
    seen, kept = set(), []
    for _, _, _, flavor, many in sorted(out):
        decl, entry = offered[flavor]
        if flavor not in seen and not entry.get("problem") and not plugins.availability(decl):
            seen.add(flavor)
            kept.append((flavor, many))
    return kept


def command(*argv):
    return subprocess.run([sys.executable, "-B", CLI, *argv], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)


def hand_over(flavor, items, index, direction):
    """the id of a new block of that flavor which took the items, or None"""
    side = SIDES.get(direction, direction)
    made = command("block", "new", flavor, "--json", *(["--split", side] if side else []))
    try:
        block = json.loads(made.stdout)["block_ids"][0]
    except (ValueError, KeyError, IndexError):
        return None
    answer, end = None, time.monotonic() + READY
    while time.monotonic() < end:
        path, about = blockapi.find(block.split(":", 1)[1])
        if path:
            if "open" in about["api"].get("methods", {}):
                try:
                    answer = blockapi.ask(path, {"method": "open", "args": {"items": items, "index": index}}, ANSWER)
                except (OSError, ValueError):
                    pass
            break
        time.sleep(0.1)
    if answer and answer.get("ok") and not (answer.get("result") or {}).get("declined"):
        return block
    command("block", "close", block)
    return None


def open_items(items, config, index=0, direction=None):
    """(ids of the blocks that opened something, the items nothing took)"""
    found = plugins.report(config)
    blocks, left, rest = [], [], list(enumerate(items))
    while rest:
        number, item = rest.pop(0)
        for flavor, many in claims(found, item["mime"]):
            group = [(number, item)]
            if many:
                group += [(n, i) for n, i in rest if flavor in dict(claims(found, i["mime"]))]
            numbers = [n for n, _ in group]
            block = hand_over(flavor, [i for _, i in group], numbers.index(index) if index in numbers else 0, direction)
            if block:
                blocks.append(block)
                rest = [(n, i) for n, i in rest if n not in numbers]
                break
        else:
            left.append(item)
    return blocks, left
