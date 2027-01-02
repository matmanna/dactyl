#!/usr/bin/env python3
"""runs the unchanged client and model code of compat/rex-bridge on a recording: one line of json per model

  python3 reference.py PATH/TO/compat/rex-bridge RECORDING"""
import importlib.machinery, importlib.util, json, os, sys

sys.dont_write_bytecode = True
folder, recording = sys.argv[1:]
sys.path.insert(0, folder)
loader = importlib.machinery.SourceFileLoader("dactyl_rex", os.path.join(folder, "dactyl-rex"))
rx = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_rex", loader))
loader.exec_module(rx)
import rexlink  # noqa: E402


class Pipe:
    """the recording in place of a server; what the client sends is dropped"""

    def __init__(self, server, rex="rex"):
        self.rfd = os.open(recording, os.O_RDONLY)

    def read(self):
        return os.read(self.rfd, 65536)

    def write(self, data):
        pass

    def close(self):
        pass


rx.Pipe = Pipe
link = rexlink.Link.__new__(rexlink.Link)
link.rx, link.ctl = rx, rx.Control("x", "x")
link.ctl.call("session.attach_all", {"event_scope": "session"})
while True:
    try:
        model = link.remote()
    except rx.Fail:
        break
    link.ctl.events.clear()
    sys.stdout.write(json.dumps(model) + "\n")
