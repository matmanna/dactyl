// run: node clients/linux/tools/test-winbuttons.mjs
// full screen, and the window's own buttons: their side, order and icons
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync, chmodSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fakeHost, eq, finish } from "./harness.mjs";

const had = { window: { platform: "linux", buttons: true, maximized: false }, shared: {}, ran: [], execs: [] };
globalThis.H = {
  window: () => had.window, layout: () => ({ theme: {} }), checking: () => false, home: () => "/home/robin", keys: () => [],
  shared: (k) => had.shared[k], setShared: (k, v) => { had.shared[k] = v; }, run: (...a) => had.ran.push(a),
  exec: async (...a) => { had.execs.push(a); return { code: had.code ?? 0, stdout: had.said }; },
};
const load = fakeHost();
const { parseButtons, windowButtons, watchButtons } = await load("dactyl-winbuttons.js");
const all = ["minimize", "maximize", "close"];

eq("GNOME's default is close alone", parseButtons("'appmenu:close'\n"), { left: [], right: ["close"] });
eq("GNOME with all three at the left", parseButtons("'close,minimize,maximize:'\n"), { left: ["close", "minimize", "maximize"], right: [] });
eq("GNOME with no colon", parseButtons("'close'\n"), { left: ["close"], right: [] });
eq("KDE's default", parseButtons("MS\nHIAX\n"), { left: [], right: all });
eq("KDE with close at the left", parseButtons("XIA\n\n"), { left: ["close", "minimize", "maximize"], right: [] });
eq("another desktop says nothing", parseButtons(""), null);

const t = { hover: 1, muted: 2, failed: 3, foreground: 4 };
const drawn = (side) => windowButtons(t, side)?.kids.flat().map((b) => b.calls.find((c) => c[0] === "id")[1].slice(3)) ?? null;
const icon = (at) => windowButtons(t, "right").kids.flat()[at].kids[0].args[0].split("/").pop();
eq("until the desktop has answered they are the usual ones", [drawn("left"), drawn("right")], [null, all]);
eq("maximize is a square", icon(1), "square.svg");
had.window.maximized = true;
eq("and restore once the window is maximized", icon(1), "restore.svg");
const names = () => windowButtons(t, "right").kids.flat().map((b) => b.calls.find((c) => c[0] === "tooltip")[1]);
eq("each says its name", names(), ["Minimize", "Restore", "Close"]);
had.window.maximized = false;
eq("maximize too", names()[1], "Maximize");

const answer = async (said) => { had.said = said; let turn; watchButtons({ spawn: (fn) => { turn = fn({ sleep: () => new Promise(() => {}) }); } }); await Promise.race([turn, new Promise((r) => setTimeout(r, 5))]); };
await answer("'close,minimize:'\n");
eq("the desktop's answer moves them", [drawn("left"), drawn("right")], [["close", "minimize"], null]);
had.code = 124;
await answer("");
had.code = 0;
eq("one that fails or takes too long changes nothing", [drawn("left"), drawn("right")], [["close", "minimize"], null]);
await answer("':'\n");
eq("a desktop with none gets none", [drawn("left"), drawn("right")], [null, null]);
await answer("");
eq("no answer brings the usual ones back", drawn("right"), all);
had.window.buttons = false;
eq("a window the desktop frames has none", drawn("right"), null);
had.window = { platform: "macos", buttons: true };
eq("nor does one on macos", drawn("right"), null);
const asked = had.execs.length;
await answer("'close:'");
eq("which is not asked", had.execs.length, asked);

const bin = mkdtempSync(join(tmpdir(), "winbuttons-"));
process.on("exit", () => rmSync(bin, { recursive: true, force: true }));
const program = (name, text) => { writeFileSync(join(bin, name), `#!/bin/sh\n${text}\n`); chmodSync(join(bin, name), 0o755); };
program("gsettings", "echo \"'close:$3'\"");
program("kreadconfig6", 'while [ $# -gt 1 ]; do case "$1" in --key) k=$2 ;; --default) d=$2 ;; esac; shift; done; [ "$k" = ButtonsOnLeft ] && echo X || echo "$d"');
const ask = (desktop) => spawnSync("sh", ["-c", had.execs[0][1][1]], { encoding: "utf8", env: { PATH: `${bin}:/usr/bin:/bin`, XDG_CURRENT_DESKTOP: desktop } }).stdout;
eq("GNOME is asked with gsettings", ask("ubuntu:GNOME"), "'close:button-layout'\n");
eq("KDE with kreadconfig", ask("KDE"), "X\nHIAX\n");
eq("other desktops are not asked", [ask("sway"), ask(""), ask("Budgie:GNOME")], ["", "", ""]);
program("gsettings", "exec sleep 8");
const began = Date.now();
ask("GNOME");
eq("one that hangs is stopped", Date.now() - began < 5000, true);

const { ExtraCommands } = await load("dactyl-extra.js");
let toggled = 0;
had.execs.length = 0;
globalThis.window = { toggle_fullscreen: () => { toggled++; } };
new ExtraCommands().run("fullscreen", {});
eq("full screen is the window's own, with no program run", [toggled, had.execs.length], [1, 0]);
finish();
