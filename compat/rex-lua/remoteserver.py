"""rex.server(label): calls on another machine's dactyl-core, sent through this one"""
import uuid

import serverinfo


class RemoteCore:
    """a core connection for one machine. addresses are that machine's own, without its name before them"""

    def __init__(self, core, label):
        self.core, self.label = core, label

    def near(self, record):
        if isinstance(record, dict) and str(record.get("address", "")).startswith(self.label + "/"):
            return dict(record, address=record["address"][len(self.label) + 1:], remote=self.label)
        return record

    def call(self, method, params=None):
        params = dict(params or {})
        if params.get("terminal"):
            params["terminal"] = self.label + "/" + str(params["terminal"])
        else:
            params["on"] = self.label
        result = self.core.call(method, params)
        if isinstance(result, dict) and isinstance(result.get("terminals"), list):
            mine = [t for t in result["terminals"] if str(t.get("address", "")).startswith(self.label + "/")]
            return dict(result, terminals=[self.near(t) for t in mine])
        return self.near(result)

    def close(self):
        pass


def make(parent, label):
    host = parent.__class__({"window": False, "machine": label})
    host.core_conn = RemoteCore(parent.core, label)
    host._features = parent.features
    host.machine = label
    host.boot = {}
    return host


def call(host, method, args, failure):
    """a method on that machine, where rex fills in no ids"""
    if method == "server.version":
        return serverinfo.version()
    if method == "server.whoami":
        return serverinfo.whoami()
    if method == "server.status":
        machines = host.core.core.call("machine.list").get("machines") or []
        found = next((m for m in machines if m.get("name") == host.machine), {})
        ident = str(uuid.uuid5(serverinfo.NAMESPACE, "machine/" + str(found.get("id") or host.machine)))
        return {"instance_id": ident, "host_id": ident, "session_count": len(host.world().sessions), "exit_empty": False,
                "rex_version": serverinfo.REX_VERSION, "api_revision": serverinfo.REVISION,
                "api_min_revision": serverinfo.MIN_REVISION, "state": found.get("state")}
    if method in ("session.attach", "session.detach", "session.attach_all", "session.bootstrap"):
        if method == "session.attach_all":
            return host.op_call({"method": method, "args": args})
        if method == "session.attach":
            host.need_session(args)
            return {"view": host.session_view(args)}
        return {}
    if method.startswith(("client.", "hosts.", "block_creator.", "server.", "machine.")):
        raise failure("not_supported: %s is only answered by this machine's server" % method)
    if method.startswith("session.") and method not in ("session.list", "session.create", "session.help"):
        host.need_session(args)
    return host.op_call({"method": method, "args": args})
