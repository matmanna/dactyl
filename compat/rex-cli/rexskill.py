"""installs the agent skill and session hook that `rex skill` manages"""
import json
import os
import shutil
import stat
import tempfile

AGENTS = ("claude", "codex", "opencode", "pi", "omp")
# ownership marks: a file or hook without them is never changed or removed
MARK = "<!-- installed by dactyl rex skill"
HOOK_MARK = "# dactyl-rex-skill"
NAMING = "name your session after your task with `dactyl session rename LABEL`"


class SkillError(Exception):
    pass


def home():
    return os.path.expanduser("~")


def user_dir(agent):
    env = os.environ
    if agent == "claude":
        return env.get("CLAUDE_CONFIG_DIR") or os.path.join(home(), ".claude")
    if agent == "codex":
        return env.get("CODEX_HOME") or os.path.join(home(), ".codex")
    if agent == "opencode":
        return os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(home(), ".config"), "opencode")
    if agent == "omp":
        return env.get("PI_CODING_AGENT_DIR") or os.path.join(home(), env.get("PI_CONFIG_DIR") or ".omp", "agent")
    return env.get("PI_CODING_AGENT_DIR") or os.path.join(home(), ".pi", "agent")


def places(agent, root):
    """(skill file, hook file or None), for the account or for the repository at root"""
    if agent is None:
        base = os.path.join(root, ".agents") if root else os.path.join(home(), ".agents")
        return os.path.join(base, "skills", "rex", "SKILL.md"), None
    if root:
        skill = {"claude": ".claude", "opencode": ".opencode"}.get(agent, ".agents")
        hook = {"claude": os.path.join(".claude", "settings.json"), "codex": os.path.join(".codex", "hooks.json")}.get(agent)
        return (os.path.join(root, skill, "skills", "rex", "SKILL.md"),
                os.path.join(root, hook) if hook else None)
    # codex reads user skills from ~/.agents, not from CODEX_HOME. pi and omp read them there too, and pi warns at
    # its start about a second one of the same name in its own folder
    base = user_dir(agent) if agent in ("claude", "opencode") else os.path.join(home(), ".agents")
    name = {"claude": "settings.json", "codex": "hooks.json"}.get(agent)
    return os.path.join(base, "skills", "rex", "SKILL.md"), os.path.join(user_dir(agent), name) if name else None


def former(agent, root):
    """where an earlier version put pi's skill, if it is there and still ours"""
    if agent != "pi":
        return None
    path = os.path.join(root, ".pi") if root else user_dir(agent)
    path = os.path.join(path, "skills", "rex", "SKILL.md")
    # people link one skills folder to the other
    if os.path.realpath(path) == os.path.realpath(places(agent, root)[0]):
        return None
    return path if skill_state(path, root, "", None)[0] in ("current", "outdated") else None


def found(agent):
    return bool(shutil.which(agent)) or os.path.isdir(user_dir(agent))


def repository():
    here = os.getcwd()
    while True:
        if os.path.exists(os.path.join(here, ".git")):
            return here
        up = os.path.dirname(here)
        if up == here:
            raise SkillError("--project needs a git repository")
        here = up


def linked_below(root, path):
    """a repository must not be able to point a write outside itself"""
    part = root
    for name in os.path.relpath(path, root).split(os.sep):
        part = os.path.join(part, name)
        if os.path.islink(part):
            return True
    return False


def read(path):
    """(text or None when absent, problem state or None)"""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None, "foreign"
        with open(path, encoding="utf-8") as f:
            return f.read(), None
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError):
        return None, "unreadable"


def write(path, text):
    """replaces path itself, so a link put there is never written through"""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    mode = 0o644
    try:
        mode = stat.S_IMODE(os.lstat(path).st_mode) if not os.path.islink(path) else mode
    except FileNotFoundError:
        pass
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".rex-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def skill_text(guide, naming):
    head, sep, body = guide.partition("\n---\n")
    head = head.replace("name: dactyl-rex", "name: rex")
    mark = f"{MARK}, session-naming={'on' if naming else 'off'} -->\n"
    extra = f"\n## your session\n\n- {NAMING}\n" if naming else ""
    return head + sep + mark + body + extra


def skill_state(path, root, guide, naming):
    """(state, naming it was installed with)"""
    folder = os.path.dirname(path)
    if root and linked_below(root, path) or os.path.islink(folder) or os.path.islink(path):
        return "foreign", None
    text, problem = read(path)
    if problem:
        return problem, None
    if text is None:
        return "missing", None
    if MARK not in text:
        return "foreign", None
    had = f"{MARK}, session-naming=on" in text
    return "current" if text == skill_text(guide, had if naming is None else naming) else "outdated", had


def ours(hook):
    return isinstance(hook, dict) and str(hook.get("command", "")).rstrip().endswith(HOOK_MARK)


def hook_command():
    return ('if [ -n "${DC_TERMINAL_ID:-}" ] && command -v dactyl >/dev/null; then dactyl whoami; fi ' + HOOK_MARK)


def load_settings(path):
    """(document, state): a file that is not the shape we know is left alone"""
    text, problem = read(path)
    if problem:
        return None, "unreadable"
    if text is None:
        return {}, None
    try:
        doc = json.loads(text) if text.strip() else {}
        hooks = doc.get("hooks", {})
        groups = hooks.get("SessionStart", [])
        if not isinstance(groups, list) or not all(isinstance(g, dict) and isinstance(g.get("hooks"), list) for g in groups):
            raise ValueError
    except (ValueError, AttributeError):
        return None, "unreadable"
    return doc, None


def installed_hooks(doc):
    return [h for g in doc.get("hooks", {}).get("SessionStart", []) for h in g["hooks"] if ours(h)]


def hook_state(path, root):
    if root and linked_below(root, path):
        return "foreign"
    doc, problem = load_settings(path)
    if problem:
        return problem
    have = installed_hooks(doc)
    if not have:
        return "missing"
    return "current" if [h.get("command") for h in have] == [hook_command()] else "outdated"


def set_hook(path, install):
    doc, problem = load_settings(path)
    if problem:
        raise SkillError(f"cannot change {path}")
    hooks = doc.setdefault("hooks", {})
    groups = []
    for g in hooks.get("SessionStart", []):
        kept = [h for h in g["hooks"] if not ours(h)]
        if len(kept) == len(g["hooks"]):
            groups.append(g)
        elif kept:
            groups.append(dict(g, hooks=kept))
    if install:
        groups.append({"hooks": [{"type": "command", "command": hook_command()}]})
    if groups:
        hooks["SessionStart"] = groups
    else:
        hooks.pop("SessionStart", None)
    if not hooks:
        doc.pop("hooks")
    # settings are often a link into a dotfiles folder, which has to stay a link
    write(os.path.realpath(path), json.dumps(doc, indent=2) + "\n")


def drop(path):
    os.unlink(path)
    try:
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass


def status(guide, agents, project):
    root = repository() if project else None
    items = []
    for agent in agents or AGENTS:
        skill, hook = places(agent, root)
        detected = found(agent)
        state = skill_state(skill, root, guide, None)[0]
        if state in ("current", "missing") and former(agent, root):
            state = "outdated"
        items.append({"agent": agent, "found": detected, "item": "skill", "path": skill, "state": state})
        items.append({"agent": agent, "found": detected, "item": "hook", "path": hook,
                      "state": hook_state(hook, root) if hook else "unsupported"})
    return items


def setup(guide, agents, project, dry_run, force, naming):
    root = repository() if project else None
    chosen = list(agents) or [a for a in AGENTS if found(a)] or [None]
    installed = [skill_state(places(a, root)[0], root, guide, None)[1] for a in AGENTS]
    installed = {had for had in installed if had is not None}
    inherited = installed.pop() if len(installed) == 1 else False
    old, shared = former("pi", root), places("pi", root)[0]
    moved = skill_state(old, root, guide, None)[1] if old else None
    results, written, refused = [], set(), set()
    for agent in chosen:
        skill, hook = places(agent, root)
        state, had = skill_state(skill, root, guide, naming)
        if state == "missing" and skill == shared:
            had = moved
        want = naming if naming is not None else had if had is not None else inherited
        if had is not None and naming is None:
            state = skill_state(skill, root, guide, want)[0]
        name = agent or "shared"
        if skill not in written:
            written.add(skill)
            action = {"current": "unchanged", "missing": "installed", "outdated": "updated"}.get(state, "conflict")
            if state == "foreign" and force:
                if root and linked_below(root, os.path.dirname(skill)):
                    action = "conflict"
                else:
                    if os.path.islink(os.path.dirname(skill)):
                        if not dry_run:
                            os.unlink(os.path.dirname(skill))
                    action = "replaced"
            if action == "conflict":
                refused.add(skill)
            if not dry_run and action in ("installed", "updated", "replaced"):
                write(skill, skill_text(guide, want))
            results.append({"agent": name, "item": "skill", "path": skill, "state": state, "action": action})
        if skill not in refused and (old := former(agent, root)):
            if not dry_run:
                drop(old)
            results.append({"agent": name, "item": "skill", "path": old, "state": "outdated", "action": "removed"})
        if hook:
            state = hook_state(hook, root)
            action = {"current": "unchanged", "missing": "installed", "outdated": "updated"}.get(state, "conflict")
            if not dry_run and action in ("installed", "updated"):
                set_hook(hook, True)
            results.append({"agent": name, "item": "hook", "path": hook, "state": state, "action": action})
    return results


def remove(guide, agents, project, dry_run):
    root = repository() if project else None
    results, seen = [], set()
    for agent in list(agents) or list(AGENTS) + [None]:
        skill, hook = places(agent, root)
        name = agent or "shared"
        if skill not in seen:
            seen.add(skill)
            state = skill_state(skill, root, guide, None)[0]
            if state in ("current", "outdated"):
                if not dry_run:
                    drop(skill)
                results.append({"agent": name, "item": "skill", "path": skill, "state": state, "action": "removed"})
        if old := former(agent, root):
            if not dry_run:
                drop(old)
            results.append({"agent": name, "item": "skill", "path": old, "state": "outdated", "action": "removed"})
        if hook and hook_state(hook, root) in ("current", "outdated"):
            if not dry_run:
                set_hook(hook, False)
            results.append({"agent": name, "item": "hook", "path": hook, "state": "current", "action": "removed"})
    return results
