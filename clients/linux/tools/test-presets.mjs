// run: node clients/linux/tools/test-presets.mjs
// the shortcut presets: what they bind, and what choosing one does to keys.json
import { readFileSync, writeFileSync, readdirSync, mkdtempSync, existsSync, rmSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { eq, finish } from "./harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "presets-"));
process.on("exit", () => rmSync(out, { recursive: true, force: true }));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
const source = (f) => readFileSync(here + f, "utf8");
const named = new Set();
for (const f of [...readdirSync(here + "shared").map((n) => `shared/${n}`), "mods/dactyl-settings/keys-names.js", "mods/dactyl-settings/keys-model.js",
  "mods/dactyl-settings/keys-presets.js", "mods/dactyl-palette/catalog.js"]) {
  const text = source(f);
  for (const [, names] of text.matchAll(/import \{([^}]*)\} from "herdr";/g)) for (const n of names.split(",")) if (n.trim()) named.add(n.trim());
  writeFileSync(join(out, f.split("/").pop()), text.replace(/from "(herdr|gpui-kit|gpui-base)";/g, 'from "./$1.js";'));
}
writeFileSync(join(out, "herdr.js"), [...named].map((n) => `export const ${n} = () => {};`).join("\n"));
writeFileSync(join(out, "gpui-kit.js"), "export const div = () => {}, svg = () => {}, Animation = {}, View = class {};");
writeFileSync(join(out, "gpui-base.js"), "export const v_flex = () => {}, h_flex = () => {}, InputState = {}, ScrollHandle = {};");
const p = await import(join(out, "keys-presets.js"));
const m = await import(join(out, "keys-model.js"));
const { COMMANDS, HIDDEN } = await import(join(out, "catalog.js"));

const json = (path) => JSON.parse(readFileSync(here + path, "utf8"));
const presets = json("key-presets.json");
const ours = json("keys.json");
const joined = (under, over) => Object.fromEntries([...new Set([...Object.keys(under), ...Object.keys(over)])].map((s) => [s, { ...under[s], ...over[s] }]));
const bases = Object.fromEntries(["linux", "macos", "windows"].map((os) => [os, joined(json(`setup/herdr-keys${os === "macos" ? ".macos" : ""}.json`), ours)]));

// herdr-app 0.1.21 as "herdr-app commands" lists it, and what Dactyl's mods handle
const stock = new Set([...COMMANDS.map((c) => c[0]), ...HIDDEN]);
const handled = new Set(["dactyl-toast.dismiss",
  ...["shared/dactyl-extra.js", "shared/dactyl-keys.js", "shared/dactyl-moves.js", "mods/dactyl-topbar/main.js"]
    .flatMap((f) => [...source(f).matchAll(/(?:command|c) === "(\w+)"/g)].map((x) => `dactyl-topbar.${x[1]}`)),
  ...readdirSync(here + "mods").filter((d) => existsSync(`${here}mods/${d}/mod.json`)).flatMap((d) => json(`mods/${d}/mod.json`).palette ?? []).map((e) => e.command),
  ...Object.values(ours).flatMap(Object.values).filter((v) => typeof v === "string" && v.startsWith("dactyl-"))]);
const exists = (value) => {
  if (typeof value === "object") return value.command === "mod.open" ? existsSync(`${here}mods/${value.args.name}/mod.json`) : exists(value.command);
  if (value.startsWith("send:")) return true;
  const name = value.split(":")[0];
  return stock.has(name) || handled.has(name);
};

eq("Rex is offered only where Rex has a client", ["linux", "macos", "windows"].map((os) => p.offered(presets, os).join(" ")),
  ["dactyl herdr tmux", "dactyl herdr rex tmux", "dactyl herdr rex tmux"]);

for (const os of ["linux", "macos", "windows"]) {
  for (const id of p.offered(presets, os)) {
    const adds = p.addsOf(presets, id, os);
    const added = Object.values(adds).flatMap(Object.entries);
    eq(`${os} ${id}: every action exists`, added.filter(([, v]) => !exists(v)), []);
    // two spellings of one press have to do the same thing
    const own = new Map();
    const twice = [];
    for (const [k, v] of added) {
      const chord = m.norm(k);
      if (own.has(chord) && own.get(chord) !== JSON.stringify(v)) twice.push(chord);
      own.set(chord, JSON.stringify(v));
    }
    eq(`${os} ${id}: no key twice in its own list`, twice, []);
    const full = p.compose(bases[os], adds);
    // what is in force with a terminal focused under one of Dactyl's layouts
    const live = new Map();
    const clash = [];
    for (const scope of ["global", "layout:dactyl", "terminal"]) {
      for (const [k, v] of Object.entries(full[scope] ?? {})) {
        const chord = m.norm(k);
        const had = live.get(chord);
        if (had?.scope === scope && JSON.stringify(had.v) !== JSON.stringify(v)) clash.push(chord);
        live.set(chord, { scope, v });
      }
    }
    eq(`${os} ${id}: no key bound to two things`, clash, []);
    const chords = [...live.keys()];
    eq(`${os} ${id}: none starts another`, chords.filter((a) => chords.some((b) => b.startsWith(`${a} `))), []);
    eq(`${os} ${id}: Ctrl+B is sent by pressing it twice`, presets[id].prefix ? live.get("ctrl-b ctrl-b")?.v : "send:\u0002", "send:\u0002");
    if (id !== "dactyl") eq(`${os} ${id}: says what it cannot map`, p.unmappedOf(presets, id, os).length > 0, true);

    const py = execFileSync("python3", ["-B", "-c", `
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("merge", sys.argv[1])
merge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge)
base, adds = json.load(sys.stdin)
print(json.dumps(merge.joined(merge.compose(base, adds), adds)))`, here + "setup/merge.py"], { input: JSON.stringify([bases[os], adds]) });
    const ordered = (x) => JSON.stringify(Object.entries(x).map(([s, b]) => [s, Object.entries(b).sort()]).sort());
    eq(`${os} ${id}: the installer composes the same keys`, ordered(JSON.parse(py)) === ordered(full), true);
  }
}

// what the person changed, through a switch and back
const clone = (x) => JSON.parse(JSON.stringify(x));
const sorted = (x) => Object.entries(x).filter(([, b]) => Object.keys(b).length).map(([s, b]) => [s, Object.entries(b).sort()]).sort();
const fresh = { preset: "dactyl", own: { set: {}, removed: {} } };
const choose = (file, state, to, os = "linux", shipped = null) => p.switchTo({ file: clone(file), state: clone(state), base: bases[os], presets, platform: os, to, shipped });

for (const os of ["linux", "macos", "windows"]) {
  const mine = clone(bases[os]);
  mine.global["f9"] = "tab.new";
  mine.global["ctrl-shift-d"] = "pane.zoom";
  delete mine.global["ctrl-shift-k"];
  mine["mod:mine"] = { x: "mine.go" };
  for (const id of p.offered(presets, os).filter((x) => x !== "dactyl")) {
    const there = choose(mine, fresh, id, os);
    eq(`${os} ${id}: own keys come along`, [there.keys.global.f9, there.keys.global["ctrl-shift-d"], there.keys.global["ctrl-shift-k"], there.keys["mod:mine"]],
      ["tab.new", "pane.zoom", undefined, { x: "mine.go" }]);
    const back = choose(there.keys, there.state, "dactyl", os);
    eq(`${os} ${id}: and back is as before`, sorted(back.keys), sorted(mine));
  }
}

const there = choose(bases.linux, fresh, "tmux");
eq("tmux has its keys", [there.keys.global["ctrl-b c"], there.keys.global["ctrl-b %"], there.keys.terminal["ctrl-b ctrl-b"]], ["tab.new", "pane.split:right", "send:\u0002"]);
eq("Dactyl's other keys stay", there.keys.global["ctrl-shift-p"], bases.linux.global["ctrl-shift-p"]);
eq("the preset's keys are the ones named", there.state.keys.includes("ctrl-b c"), true);
eq("reset goes to the preset's key", m.reset(m.assign(there.keys, there.defaults, "dactyl", m.rows(there.keys, there.defaults, "dactyl").find((r) => r.title === "New tab"), "f9", "ctrl-b c"),
  there.defaults, "dactyl", m.rows(there.keys, there.defaults, "dactyl").find((r) => r.title === "New tab")).global["ctrl-b c"], "tab.new");

// a change made under a preset
const edited = clone(there.keys);
delete edited.global["ctrl-b c"];
edited.global["f8"] = "tab.new";
const other = choose(edited, there.state, "herdr");
eq("a change made under a preset goes along", [other.keys.global["ctrl-b c"], other.keys.global.f8], [undefined, "tab.new"]);
const again = choose(other.keys, other.state, "tmux");
eq("and is there again", sorted(again.keys), sorted(edited));
const undone = clone(again.keys);
undone.global["ctrl-b c"] = "tab.new";
delete undone.global.f8;
eq("a change taken back is forgotten", choose(undone, again.state, "dactyl").state.own, { set: {}, removed: {} });

// a person who has the prefix for something else keeps it
const leader = clone(bases.linux);
leader.global["ctrl-b"] = "dactyl-topbar.leader_ctrl-b";
const kept = choose(leader, fresh, "tmux");
eq("their ctrl-b stays and the preset says how many keys that holds", [kept.keys.global["ctrl-b"], kept.keys.global["ctrl-b c"], kept.blocked > 30], ["dactyl-topbar.leader_ctrl-b", undefined, true]);
eq("and back is as before", sorted(choose(kept.keys, kept.state, "dactyl").keys), sorted(leader));

eq("a file that was replaced is not taken for their changes", choose({ global: { "cmd-t": "tab.new" } }, there.state, "dactyl").state.own, { set: {}, removed: {} });
eq("a missing file gets the preset", choose(null, fresh, "herdr").keys.global["ctrl-b v"], "pane.split:right");
eq("what install recorded as gone stays recorded", choose(bases.linux, fresh, "tmux", "linux", { global: { "ctrl-shift-l": null } }).shipped.global["ctrl-shift-l"], null);
const refused = (file) => { try { choose(file, fresh, "tmux"); return null; } catch (e) { return e.message; } };
eq("a hand edit that is not a list of shortcuts is refused", refused({ global: "tab.new" }), "keys.json has a part that is not a list of shortcuts, so nothing was changed");

// what menus and tooltips say
const { formatChord } = await import(join(out, "dactyl-shortcut.js"));
eq("a sequence is named key by key", ["ctrl-b c", "ctrl-b shift-x", "ctrl-b %", "ctrl-b -"].map(formatChord), ["Ctrl+B then C", "Ctrl+B then Shift+X", "Ctrl+B then %", "Ctrl+B then -"]);
eq("and as keycaps", m.caps("ctrl-b %"), [["Ctrl", "B"], ["%"]]);
finish();
