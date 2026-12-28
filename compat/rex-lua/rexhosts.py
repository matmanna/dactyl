"""rex's hosts, which are the machines dactyl-core reaches over ssh"""
import rexlayout

# the endpoints as they were given. ssh takes no socket path, so dactyl-core is not told it
DOC = "rex-hosts"


class BadEndpoint(Exception):
    pass


def ssh_target(endpoint):
    if not isinstance(endpoint, str) or not endpoint.startswith("ssh://"):
        raise BadEndpoint("the endpoint %s (dactyl-core reaches machines over ssh://)" % endpoint)
    target = endpoint[len("ssh://"):].partition("/")[0]
    if not target:
        raise BadEndpoint("the endpoint %s (it names no machine)" % endpoint)
    return target


def listed(call):
    try:
        given = (call("doc.get", {"name": DOC}) or {}).get("value") or {}
    except Exception:
        given = {}
    out = []
    for m in (call("machine.list") or {}).get("machines") or []:
        kept = given.get(m.get("id")) if isinstance(given, dict) else None
        ways = [kept] if isinstance(kept, str) else [e for e in (m.get("target"), m.get("via")) if isinstance(e, str) and e]
        out.append({"id": m.get("id"), "label": m.get("name"), "state": m.get("state"), "endpoints": ways, "why": m.get("why")})
    return out


def find(call, host):
    return next((h for h in listed(call) if host in (h["id"], h["label"])), None)


def add(call, label, endpoint):
    made = call("machine.add", {"name": label, "target": ssh_target(endpoint)})
    if "/" in endpoint[len("ssh://"):].rstrip("/"):
        rexlayout.edit(call, lambda doc: doc.update({made["id"]: endpoint}), DOC)
    return find(call, made["id"])


def remove(call, host):
    call("machine.rm", {"machine": host["label"]})
    rexlayout.edit(call, lambda doc: doc.pop(host["id"], None), DOC)


def availability(state):
    return {"state": "available" if state == "connected" else "unavailable"}
