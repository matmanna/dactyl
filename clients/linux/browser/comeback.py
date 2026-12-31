"""the command that brings the browser back after a restart (OSC 7577), and what of an address goes in it"""
import base64
import hashlib
import os
import re
import time
from urllib.parse import unquote, urlsplit

import pagelog
import termio

BLANK = "about:blank"
LONG = 2000
# dactyl-core takes 64 words, and 8192 bytes for the whole report
TABS, ROOM = 56, 7900
# the pane was made for the browser, and its profile was not the kept one
FLAGS = ("--pane", "--spare")

NAME = re.compile(r"token|secret|passw|passphrase|credential|api[-_]?key|auth|bearer|private|access[-_]key|sshpass|_pwd"
                  r"|^(?:pw|pswd|otp|ott|confirm|reset|verify|state|nonce|hash|invite|invitation|magic|confirmation|signed|policy)$", re.I)
KEY = re.compile(r"(?:sk-|[sr]k_live_|gh[pousr]_|github_pat_|glpat-|xox[abps]-|eyJ|AKIA|-----BEGIN)")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
TURNS = re.compile(r"[A-Za-z][0-9]+[A-Za-z]|[0-9][A-Za-z]+[0-9]")
LOGIN = re.compile(r"[^:/@]*:[^/@]+@")
# what comes after one of these in a path lets in whoever has it
OPENS = {"accept-invitation", "accept-invite", "activate", "activation", "api-key", "apikey", "callback", "confirm",
         "confirm-email", "confirmation", "forgot-password", "invitation", "invitations", "invite", "invites",
         "join", "login", "magic", "magic-link", "one-time", "otp", "password", "password-reset", "reset",
         "reset-password", "share", "shared", "shared-invite", "sign-in", "signin", "sso", "token", "unlock",
         "unsubscribe", "verification", "verify", "verify-email", "webhook", "webhooks"}
COMMITS = {"blame", "blob", "commit", "commits", "compare", "raw", "tree"}


def plain(text):
    """the text without its percent signs, None when they are nested too deep to tell"""
    for _ in range(6):
        text, before = unquote(text), text
        if text == before:
            return text
    return None


def private(name):
    return pagelog.credential(name) or bool(NAME.search(name))


def scrambled(run):
    """digits or capital letters all over it, and not where the words of a name such as HowToWrite start"""
    words = re.findall("[A-Z]+(?![a-z])|[A-Z]?[a-z]+", run)
    return len(words) > (0 if re.search("[0-9]", run) else 2) and sum(map(len, words)) / len(words) < 3


def opaque(text):
    """whether it looks like a key, a hash or another text that a machine made up"""
    text = UUID.sub("", text)
    runs = re.findall("[A-Za-z0-9]+", text)
    mixed = [r for r in runs if TURNS.search(r) or scrambled(r)]
    return (bool(KEY.match(text)) or sum(map(len, mixed)) >= 12 or any(len(r) >= 32 for r in runs)
            or any(len(r) >= 16 and re.search("[0-9]", r) and re.search("[A-Za-z]", r) for r in runs))


def telling(text):
    """whether a path, or what follows a #, has something in it that could let somebody in"""
    text = plain(text)
    if text is None or LOGIN.search(text):
        return True
    before = ""
    for piece in re.split("[/?&#;!]", text):
        name, given, value = piece.partition("=")
        if piece and before in OPENS or given and (private(name) or solid(value)):
            return True
        if opaque(piece) and not (before in COMMITS and re.fullmatch("[0-9a-f]{40}", piece)):
            return True
        before = piece.lower().replace("_", "-") if piece else before
    return False


def solid(value):
    """dactyl-core takes such a value for a key, and then keeps nothing of the command"""
    return bool(re.fullmatch(r"(?=.*[0-9])(?=.*[A-Za-z])[\w+=-]{32,}", value)) and not UUID.fullmatch(value[-36:])


def query(text):
    """the parts of a query that are kept: none when one of them has the name of a credential"""
    out = []
    for part in text.split("&"):
        name, given, value = part.partition("=")
        if plain(name) is None or private(plain(name)):
            return ""
        value = value.replace("+", "%20")
        said = plain(value)
        if not part or said is None or len(said) > 200 or re.search("[=@]|://", said) or opaque(plain(name)) or telling(value) or solid(value):
            continue
        out.append(name + given + value)
    return "&".join(out)


def kept(url):
    """what is saved of a tab's address, None when that is nothing"""
    if url in ("", BLANK):
        return BLANK
    if not url.isprintable() or " " in url or "\\" in url:
        return None
    try:
        parts = urlsplit(url)
        host = parts.netloc.rpartition("@")[2]
        parts.port
    except ValueError:
        return None
    if parts.scheme == "file" and len(url) > ROOM:
        return None
    if parts.scheme == "file":
        return None if parts.netloc or not parts.path.startswith("/") or "=" in parts.path and telling(parts.path) else "file://" + parts.path
    if parts.scheme not in ("http", "https") or not re.fullmatch(r"[\w.:\[\]-]+", host):
        return None
    site = f"{parts.scheme}://{host}"
    if len(url) > LONG or telling(parts.path):
        return site + "/"
    asked = query(parts.query)
    place = parts.fragment
    if len(place) > 200 or re.search("[=&?@]|://", plain(place) or "=") or telling(place):
        place = ""
    return site + (parts.path or "/") + ("?" + asked if asked else "") + ("#" + place if place else "")


def command(program, urls, front, flags=()):
    """opens these tabs again. when not all fit, those closest to the one in front"""
    words = [program, "resume", *flags]
    room = ROOM - sum(size(w) for w in words)
    found = sorted(((n, kept(url)) for n, url in enumerate(urls)), key=lambda each: abs(each[0] - front))
    found, taken = [each for each in found if each[1]] or [(0, BLANK)], []
    for each in found[:TABS]:
        if size(each[1]) <= room:
            room -= size(each[1])
            taken.append(each)
    first = taken[0] if taken else (0, BLANK)
    tabs = sorted(taken or [first])
    return [*words, str(tabs.index(first) + 1), *(url for _, url in tabs)]


def size(word):
    return (len(word.encode("utf-8", "replace")) + 2) // 3 * 4 + 1


def read(words):
    """what resume was given: (addresses, which is in front, flags), or None"""
    words, flags = list(words), []
    while words and words[0] in FLAGS:
        flags.append(words.pop(0))
    if len(words) < 2 or not re.fullmatch("[0-9]{1,3}", words[0]):
        return None
    urls = [BLANK if w == BLANK else termio.address(w, typed=False) or BLANK for w in words[1:]]
    return urls, min(max(int(words[0]) - 1, 0), len(urls) - 1), flags


def report(argv=None):
    """tells dactyl-core to run this after a restart, or with nothing to run no program of this process"""
    token = os.environ.get("OSC7577_TOKEN")
    if not token:
        return b""
    try:
        what = "argv=" + ",".join(base64.b64encode(a.encode()).decode() for a in argv) if argv else "clear=1"
    except UnicodeError:
        return b""
    body = "pid=%d:time=%d:%s" % (os.getpid(), time.time(), what)
    return ("\x1b]7577;%s:mac=%s\x1b\\" % (body, hashlib.sha256(f"{body}:{token}".encode()).hexdigest())).encode()
