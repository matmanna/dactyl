"""what rex's server.* methods say about the server, answered for dactyl-core"""
import hashlib
import os
import platform
import socket
import sys
import time
import uuid

# the rex whose api the lua layer follows. programs compare the revision before they use a call
REX_VERSION, REVISION, MIN_REVISION = "1.1.0-preview.4", 69, 0
# dactyl-rexd makes its host_id the same way
NAMESPACE = uuid.UUID("7d3f1c0a-5b2e-4f6e-9a57-2d5a1b9e0c41")


def host_id():
    return str(uuid.uuid5(NAMESPACE, "%s/%d" % (socket.gethostname(), os.getuid())))


def version():
    cpu = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    return {"rex_version": REX_VERSION, "platform": sys.platform + "_" + cpu, "dirty": False,
            "api_revision": REVISION, "api_min_revision": MIN_REVISION}


def config(path):
    import plugins
    try:
        with open(path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
    except (OSError, TypeError):
        digest = ""
    return {"generation": plugins.generation(), "hash": digest}


def fields(core, sessions, path, address=None):
    """rex's server.status fields from dactyl-core's own"""
    from clientactions import stamp
    core_id = (core.get("core") or {}).get("id") or ""
    out = {
        "pid": core.get("pid"), "host_id": host_id(), "exit_empty": False, "session_count": sessions,
        # a new process is a new instance, and dactyl-core's own id outlives one
        "instance_id": str(uuid.uuid5(NAMESPACE, "%s/%s" % (core_id, core.get("pid")))),
        "started_at": stamp(int(time.time() * 1000) - int(core.get("uptime_ms") or 0)),
        "rex_version": REX_VERSION, "api_revision": REVISION, "api_min_revision": MIN_REVISION, "config": config(path),
    }
    if address:
        out["listeners"] = [{"endpoint": "unix://" + address, "addresses": [address], "transport": "unix", "primary": True}]
    return out


def whoami():
    import pwd

    from clientactions import principal
    try:
        name = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        name = None
    return {"principal": {**principal(), "pid": os.getpid()}, **({"account": name} if name else {})}


def keymap(summary, path):
    """client.keymap, from what the configuration file declares"""
    exists = bool(path and os.path.isfile(path))
    actions = [{**{k: a[k] for k in ("name", "title", "description", "category", "keywords", "repeats", "source") if a.get(k)},
                "kind": "config"} for a in summary.get("actions") or []]
    bindings = []
    for b in summary.get("bindings") or []:
        entry = {"keys": b["key"].split(">"), "action": b.get("action") or "", "source": b.get("source")}
        entry.update({k: b[k] for k in ("mode", "args") if b.get(k)})
        bindings.append(entry)
    return {"bindings": bindings, "actions": actions, "modes": summary.get("modes") or [],
            "config": {**config(path), "exists": exists, "path": path or ""},
            "diagnostics": [{"severity": i["level"], "source": i["at"], "message": i["text"]} for i in summary.get("issues") or []]}
