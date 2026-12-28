"""rex's floating layers: blocks shown over a window's layout, at bounds of their own

a layer is what its blocks' labels say, so it ends with them and every client reads the same one"""
import json
import time

import rexlayout

L_LAYER = "rex.layer"
LONGEST_KEY = 128


def parse(block):
    """the layer a block says it is in, or None. a block placed in a window's layout is in none"""
    if block["window"] or not block["visible"]:
        return None
    try:
        layer = json.loads((block["rec"].get("labels") or {}).get(L_LAYER) or "null")
    except ValueError:
        return None
    if not isinstance(layer, dict) or not isinstance(layer.get("id"), str) or not isinstance(layer.get("window"), str):
        return None
    return layer


class Layers:
    """for a Host"""

    def layers_of(self, world, session):
        """a session's floating layers, the one at the back first"""
        found = {}
        raws = {w["raw"] for w in session["windows"]} if session else set()
        for b in world.blocks:
            layer = parse(b)
            if layer and layer["window"] in raws:
                found.setdefault(layer["id"], {**layer, "blocks": []})["blocks"].append(b)
        return sorted(found.values(), key=lambda x: (x.get("order") or 0, x["id"]))

    def layer_view(self, layer):
        ids = {b["addr"]: b["id"] for b in layer["blocks"]}
        root = layer.get("root") or {"type": "block", "content": {"terminal": layer["blocks"][0]["addr"]}}
        tree = rexlayout.tree(root, ids, lambda node, n, nested: "split:%s/%d" % (node, n) if nested else "split:%s" % node)
        order = rexlayout.leaves(root)
        blocks = sorted(layer["blocks"], key=lambda b: order.index(b["addr"]) if b["addr"] in order else len(order))
        out = {"layer_id": layer["id"], "kind": "floating", "bounds": layer["bounds"], "layout": tree,
               "blocks": [self.placed_info(b) for b in blocks]}
        if layer.get("state") == "minimized":
            out["state"] = "minimized"
        return out

    def bounds(self, value):
        ok = isinstance(value, list) and len(value) == 4 and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in value)
        if not ok:
            raise self.failure("bad_request: bounds is [x, y, w, h], as fractions of the window", False)
        x, y, w, h = value
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > 1 + 1e-9 or y + h > 1 + 1e-9:
            raise self.failure("bad_request: bounds must fit inside the window, with a width and height above 0", False)
        return value

    def write_layer(self, layer, addrs=None):
        text = json.dumps({k: v for k, v in layer.items() if k != "blocks"}, sort_keys=True)
        for addr in addrs or [b["addr"] for b in layer["blocks"]]:
            self.label(addr, {L_LAYER: text})

    def find_layer(self, args, key="layer_id"):
        """(the session's layers, the one named). (layers, None) for a window's own layout"""
        world, _, session = self.target(args)
        ident = args.get(key)
        if not ident:
            raise self.failure(f"bad_request: {key} is required", False)
        layers = self.layers_of(world, session)
        hit = next((x for x in layers if x["id"] == ident), None)
        if not hit and not any("layer:" + w["raw"] == ident for w in (session["windows"] if session else [])):
            raise self.failure("not_found: no layer " + str(ident), False)
        return layers, hit

    def floating(self, args):
        layers, layer = self.find_layer(args)
        if not layer:
            raise self.failure("bad_request: that layer is the window's own layout", False)
        return layers, layer

    def front(self, layers, window):
        return max([x.get("order") or 0 for x in layers if x["window"] == window] + [0]) + 1

    def show_window(self, raw):
        if self.window and self.shown().get("tab") != raw:
            self.herdr(["do", "tab.select", json.dumps({"id": raw})])

    def session_new_layer(self, args):
        bounds = self.bounds(args.get("bounds"))
        if not args.get("layout"):
            raise self.failure("bad_request: a layout is required", False)
        world, session, window = self.window_in(args)
        layers = self.layers_of(world, session)
        key = args.get("idempotency_key")
        if key is not None and (not isinstance(key, str) or len(key.encode()) > LONGEST_KEY):
            raise self.failure(f"bad_request: idempotency_key has at most {LONGEST_KEY} bytes", False)
        again = next((x for x in layers if key and x.get("key") == key), None)
        if again:
            return {"layer_id": again["id"], "block_ids": [b["id"] for b in again["blocks"]]}
        tree, made = self.create(args["layout"], {rexlayout.L_DETACHED: session["raw"]})
        layer = {"id": "layer:" + rexlayout.new_id("fl"), "window": window["raw"], "bounds": bounds,
                 "order": self.front(layers, window["raw"])}
        if key:
            layer["key"] = key
        if len(made) > 1:
            layer["root"] = tree
        if args.get("focus"):
            self.show_window(window["raw"])
            layer["focus"] = int(time.time() * 1000)
        self.write_layer(layer, made)
        return {"layer_id": layer["id"], "block_ids": ["block:" + a for a in made]}

    def session_float_block(self, args):
        bounds = self.bounds(args.get("bounds"))
        addr = self.resolve(args.get("block_id"))
        world, _, session = self.target(args)
        block = next((b for b in world.blocks if b["addr"] == addr), None)
        if block and parse(block):
            raise self.failure("bad_request: the block is already in a floating layer", False)
        if not block or not block["window"]:
            raise self.failure("not_found: the block is not in a window", False)
        window, session = block["window"], block["session"]
        if len(window["blocks"]) == 1:
            raise self.failure("conflict: it is the last block of its window, and dactyl keeps no window without one", False)
        layer = {"id": "layer:" + rexlayout.new_id("fl"), "window": window["raw"], "bounds": bounds,
                 "order": self.front(self.layers_of(world, session), window["raw"])}
        self.session_detach_block({"block_id": "block:" + addr})
        self.write_layer(layer, [addr])
        return {"layer_id": layer["id"]}

    def session_close_layer(self, args):
        _, layer = self.floating(args)
        for b in layer["blocks"]:
            self.close_block(b["addr"])
        return {}

    def session_resize_layer(self, args):
        bounds = self.bounds(args.get("bounds"))
        _, layer = self.floating(args)
        if bounds != layer["bounds"]:
            self.write_layer({**layer, "bounds": bounds})
        return {}

    def session_set_layer_state(self, args):
        state, focus = args.get("state"), bool(args.get("focus"))
        if state not in ("normal", "minimized"):
            raise self.failure("bad_request: state is normal or minimized", False)
        if focus and state == "minimized":
            raise self.failure("bad_request: a minimized layer cannot take focus", False)
        layers, layer = self.find_layer(args)
        if not layer:
            if state == "minimized":
                raise self.failure("bad_request: the window's own layout cannot be minimized", False)
            if focus and self.window:
                self.show_window(args["layer_id"].split(":", 1)[-1])
            return {}
        was = layer.get("state") or "normal"
        if was == state and not focus:
            return {}
        layer.pop("state", None)
        layer.pop("focus", None)
        if state == "minimized":
            layer["state"] = state
        if focus:
            self.show_window(layer["window"])
            layer["focus"] = int(time.time() * 1000)
            layer["order"] = self.front([x for x in layers if x is not layer], layer["window"])
        self.write_layer(layer)
        return {}

    def stack(self, args, above):
        layers, layer = self.floating(args)
        peers = [x for x in layers if x["window"] == layer["window"] and x is not layer]
        beside = args.get("relative_layer_id")
        at = len(peers) if above else 0
        if beside:
            if beside == layer["id"]:
                raise self.failure("bad_request: relative_layer_id is the layer itself", False)
            _, other = self.find_layer(args, "relative_layer_id")
            if not other or other["window"] != layer["window"]:
                raise self.failure("bad_request: relative_layer_id is another floating layer of the same window", False)
            at = next(i for i, x in enumerate(peers) if x["id"] == beside) + (1 if above else 0)
        peers.insert(at, layer)
        for i, x in enumerate(peers, 1):
            if x.get("order") != i:
                self.write_layer({**x, "order": i})
        return {}

    def session_raise_layer(self, args):
        return self.stack(args, True)

    def session_lower_layer(self, args):
        return self.stack(args, False)
