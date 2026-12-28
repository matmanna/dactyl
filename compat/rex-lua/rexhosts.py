"""rex's hosts: the machines dactyl-core reaches over ssh, and those it cannot reach because it is not on them

on such a host the bridge (compat/rex-bridge) starts terminals through the host's rex server, else over plain ssh
"""
import base64
import json
import os
import shlex
import signal
import subprocess
import sys

import rexlayout

# the endpoints as they were given: ssh takes no socket path, so dactyl-core is not told it. a host that
# dactyl-core does not know has its whole entry here
DOC = "rex-hosts"
L_HOST, L_STATE, L_SESSION, L_NAME = "rex.host", "rex.host.state", "rex.host.session", "rex.host.name"
HERE = os.path.dirname(os.path.realpath(__file__))
BRIDGE = next((os.path.realpath(p) for p in (os.path.join(HERE, "..", f, "dactyl-rex") for f in ("rex-bridge", "rex")) if os.path.isfile(p)), None)
ONLY_SSH = "no dactyl-core and no Rex server there, so its tabs are plain ssh connections"
# seconds for the bridge to log in, ask and answer
REPLY = 45


class BadEndpoint(Exception):
    pass


class Unreached(Exception):
    pass


class Refused(Exception):
    pass


def ssh_target(endpoint):
    if not isinstance(endpoint, str) or not endpoint.startswith("ssh://"):
        raise BadEndpoint("the endpoint %s (dactyl-core reaches machines over ssh://)" % endpoint)
    target = endpoint[len("ssh://"):].partition("/")[0]
    if not target:
        raise BadEndpoint("the endpoint %s (it names no machine)" % endpoint)
    return target


def notes(call):
    try:
        given = (call("doc.get", {"name": DOC}) or {}).get("value")
    except Exception:
        given = None
    return given if isinstance(given, dict) else {}


def listed(call):
    given, out = notes(call), []
    for m in (call("machine.list") or {}).get("machines") or []:
        kept = given.get(m.get("id"))
        ways = [kept] if isinstance(kept, str) else [e for e in (m.get("target"), m.get("via")) if isinstance(e, str) and e]
        out.append({"id": m.get("id"), "label": m.get("name"), "state": m.get("state"), "endpoints": ways, "why": m.get("why"),
                    "way": "dactyl-core"})
    own = {i: h for i, h in given.items() if isinstance(h, dict)}
    if own:
        tabs = [t.get("labels") or {} for t in call("terminal.list").get("terminals") or [] if t.get("state") == "live"]
        for ident, h in own.items():
            seen = {t.get(L_STATE) for t in tabs if t.get(L_HOST) == ident}
            state = h.get("state") if not seen else "connected" if "available" in seen else "unreachable"
            out.append({"id": ident, "label": h.get("label"), "state": state, "endpoints": [h.get("endpoint")],
                        "why": h.get("why") if state == h.get("state") else None, "way": h.get("way")})
    return out


def find(call, host):
    return next((h for h in listed(call) if host in (h["id"], h["label"])), None)


def bridge(command, endpoint, *args, given=None):
    """one answer from the bridge about this endpoint"""
    if not BRIDGE:
        raise Unreached("the bridge to Rex servers is not installed")
    try:
        got = subprocess.run([sys.executable, "-B", BRIDGE, command, "-S", endpoint, *args], input=json.dumps(given or {}),
                             capture_output=True, text=True, errors="replace", timeout=REPLY)
    except subprocess.TimeoutExpired:
        raise Unreached("no answer within %d s" % REPLY)
    if got.returncode:
        raise Unreached(((got.stderr.strip().splitlines() or ["no reason given"])[-1]).removeprefix("dactyl-rex: "))
    return json.loads(got.stdout)


def note(call, ident, **values):
    def change(doc):
        if isinstance(doc.get(ident), dict):
            doc[ident].update(values)
    rexlayout.edit(call, change, DOC)


def look(call, host):
    """asks a host of the bridge how it can be reached now"""
    try:
        way = bridge("host-probe", host["endpoints"][0])["way"]
    except Unreached as e:
        note(call, host["id"], state="unreachable", why=str(e))
        raise
    if way == "ssh" and host["way"] == "rex":
        why = "its Rex server does not answer"
        note(call, host["id"], state="unreachable", why=why)
        raise Unreached(why)
    note(call, host["id"], way=way, state="connected", why=ONLY_SSH if way == "ssh" else None)
    return way


def add(call, label, endpoint):
    target = ssh_target(endpoint)
    if any(h["label"] == label and h["way"] != "dactyl-core" for h in listed(call)):
        raise Refused("a host named %s is already there" % label)
    try:
        made = call("machine.add", {"name": label, "target": target})["id"]
        if "/" in endpoint[len("ssh://"):].rstrip("/"):
            rexlayout.edit(call, lambda doc: doc.update({made: endpoint}), DOC)
    except Exception as e:
        if getattr(e, "kind", None) != "hc_missing":
            raise
        way = bridge("host-probe", endpoint)["way"]
        made = rexlayout.new_id("host")
        entry = {"label": label, "endpoint": endpoint, "way": way, "state": "connected", "why": ONLY_SSH if way == "ssh" else None}
        rexlayout.edit(call, lambda doc: doc.update({made: entry}), DOC)
    return find(call, made)


def remove(call, host):
    if host.get("way", "dactyl-core") == "dactyl-core":
        call("machine.rm", {"machine": host["label"]})
    rexlayout.edit(call, lambda doc: doc.pop(host["id"], None), DOC)


def rename(call, host, label):
    if host["way"] == "dactyl-core":
        call("machine.rename", {"machine": host["label"], "new_name": label})
    elif find(call, label):
        raise Refused("a host named %s is already there" % label)
    else:
        note(call, host["id"], label=label)


def tabs(call, host):
    return [t for t in call("terminal.list").get("terminals") or [] if t.get("state") == "live" and (t.get("labels") or {}).get(L_HOST) == host["id"]]


def connect(call, host):
    """reach the host now, and have the tabs that lost it try again at once"""
    if host["way"] == "dactyl-core":
        return call("machine.connect", {"machine": host["label"]})
    look(call, host)
    for t in tabs(call, host):
        # labels can be set by anyone, and this signal ends a program that does not expect it
        if t.get("pid") and BRIDGE in (t.get("argv") or [])[:3] and t["labels"].get(L_STATE) == "unavailable":
            try:
                os.kill(t["pid"], signal.SIGUSR1)
            except OSError:
                pass


def start(call, host, params, options, command):
    """terminal.run for a host of the bridge: a terminal here that shows one there"""
    endpoint, labels = host["endpoints"][0], dict(params["labels"])
    way = host["way"] if host["way"] == "rex" else look(call, host)
    labels.update({L_HOST: host["id"], L_NAME: host["label"], L_STATE: "available"})
    base, there = [sys.executable, "-B", BRIDGE], None
    if way == "rex":
        beside = [t["labels"] for t in tabs(call, host) if t["labels"].get(rexlayout.SPACE) == labels.get(rexlayout.SPACE)]
        want = {"label": host["label"], "options": options,
                "session": next((b[L_SESSION] for b in beside if b.get(L_SESSION)), "")}
        there = bridge("host-new", endpoint, given=want)
        if there.get("refused"):
            raise Refused(there["refused"])
        labels[L_SESSION] = there["session"]
        argv = base + ["attach", "-S", endpoint, "--follow", "--host", there["block"]]
    else:
        line = " ".join(shlex.quote(c) for c in command) if command else 'exec "${SHELL:-/bin/sh}" -l'
        env = options.get("env") or {}
        if env:
            line = "env " + " ".join(shlex.quote("%s=%s" % (k, v)) for k, v in env.items()) + " " + (line if command else "sh -c " + shlex.quote(line))
        if options.get("cwd"):
            line = "cd %s && %s" % (shlex.quote(options["cwd"]), line)
        argv = base + ["host-ssh", "-S", endpoint]
        if command or env or options.get("cwd"):
            argv += ["--command", base64.b64encode(line.encode()).decode()]
    params = {k: v for k, v in params.items() if k not in ("on", "env", "cwd")}
    return call("terminal.run", {**params, "argv": argv, "labels": labels, "cwd": os.path.expanduser("~"), "keep": True})


def of(rec):
    """(host id, availability) of a terminal that shows one on a host of the bridge, or None"""
    labels = rec.get("labels") or {}
    if labels.get(L_HOST):
        return labels[L_HOST], {"state": labels.get(L_STATE) or "available"}


def availability(state):
    return {"state": "available" if state == "connected" else "unavailable"}
