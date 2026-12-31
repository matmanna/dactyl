"""rex's resume.trust settings as the rules dactyl-core reads from its config.toml. printed for the person to add, never written"""
import json
import re

TRUST = "resume.trust."


def written(word):
    """a word of a rule, or None when core's rules cannot say it"""
    if isinstance(word, dict):
        # a folder it must be under cannot be said, and any word would be more than was asked for
        return "*" if word.get("matcher") in ("uuid", "id", "name", "any") and not word.get("prefix") else None
    if not isinstance(word, str) or word == "*" or re.search(r"[\x00-\x1f\x7f-\x9f]", word):
        return None
    return word


def rule(name, value):
    """(match, action), or a string that says why there is none"""
    if value is False:
        return ([name, "*"], "never") if written(name) else "its name is not a program's"
    if not isinstance(value, dict):
        return "it is not a rule"
    if not value.get("detect"):
        return "dactyl-core already starts again a program that asks for it"
    left = [k for k in ("run", "dir", "except") if value.get(k) is not None]
    if left:
        return "dactyl-core's rules have no " + " or ".join(left)
    command = value.get("command")
    words = [written(w) for w in command] if isinstance(command, list) else []
    if not words or None in words or words[0] == "*":
        return "its command cannot be written as one of dactyl-core's rules"
    return words, "relaunch"


def rules(settings):
    last = {s["key"][len(TRUST):]: s["value"] for s in settings or [] if str(s.get("key")).startswith(TRUST)}
    return [(name, rule(name, value)) for name, value in last.items()]


def toml(settings):
    out = []
    for name, found in rules(settings):
        if isinstance(found, str):
            out.append("# %s: %s" % (json.dumps(name), found))
        else:
            open_end = found[1] == "relaunch" and found[0][-1] == "*"
            out.append(("# the * at the end fits any more words, or none\n" if open_end else "") + "[[resume.rule]]\nmatch = [%s]\naction = \"%s\"" % (", ".join(json.dumps(w, ensure_ascii=False) for w in found[0]), found[1]))
    return "\n\n".join(out) + "\n" if out else ""
