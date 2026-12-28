// run: node clients/linux/tools/test-settings-blocks.mjs
// the Blocks section, drawn with stand-ins for herdr-app and reading and writing through the real rex command
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, chmodSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const rex = new URL("../../../compat/rex-cli/rex", import.meta.url).pathname;
const python = execFileSync("python3", ["-c", "import sys; print(sys.executable)"], { encoding: "utf8" }).trim();
const dir = mkdtempSync(join(tmpdir(), "settings-blocks-"));
process.on("exit", () => rmSync(dir, { recursive: true, force: true }));
mkdirSync(join(dir, "bin"));
for (const name of ["chromium", "brave", "helium"]) {
  writeFileSync(join(dir, "bin", name), "#!/bin/sh\n");
  chmodSync(join(dir, "bin", name), 0o755);
}
const env = { HOME: dir, XDG_CONFIG_HOME: join(dir, "config"), XDG_STATE_HOME: dir, XDG_RUNTIME_DIR: dir, PATH: join(dir, "bin") };
const file = () => JSON.parse(readFileSync(join(dir, "config/dactyl/browser.json"), "utf8"));

const world = { shared: {}, toasts: [], broken: false };
const colors = Object.fromEntries("background foreground muted dim border accent selected hover popover chrome needs blocked".split(" ").map((k) => [k, "#808080ff"]));
const host = {
  exec: async (_command, args) => {
    if (args[0] !== "block") return { code: 1, stdout: "", stderr: "" };
    if (world.broken) return { code: 3, stdout: "", stderr: "Error: this copy of dactyl has no browser\n" };
    const r = spawnSync(python, ["-B", rex, ...args], { env, encoding: "utf8" });
    return { code: r.status, stdout: r.stdout, stderr: r.stderr };
  },
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; }, notify: (n) => world.toasts.push(n),
  theme: () => colors, themes: () => [], layouts: () => [], layout: () => null, layoutOptions: () => ({}), settings: () => ({}), fonts: () => [],
  machines: () => [], spaces: () => [], updates: () => null, checking: () => false, readTextFile: async () => null, appHome: () => "/a", home: () => "/h", props: () => ({ section: "blocks" }),
};
globalThis.H = new Proxy(host, { get: (t, k) => t[k] ?? (() => undefined) });

const mod = "mods/dactyl-settings/";
const load = fakeHost(Object.fromEntries(["main.js", "model.js", "system.js", "keys-model.js", "keys-names.js", "keys-panel.js", "rows-behavior.js", "rows-blocks.js", "rows-system.js", "rows-terminal.js"].map((f) => [f, mod + f])));
const { default: Settings } = await load("main.js");
const { parseBlocks } = await load("dactyl-blocks.js");

const jobs = [];
const cx = { notify() {}, stop_propagation() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }), timer: { after() {} }, spawn: (fn) => jobs.push(fn(cx)), sleep: () => new Promise(() => {}), bind_keys() {} };
const types = JSON.parse(spawnSync(python, ["-B", rex, "block", "types", "--json"], { env, encoding: "utf8" }).stdout);
types.block_types.push({ flavor: "example.demo.clock", title: "Clock", description: "the time", state: "available" });
world.shared["dactyl.blocks"] = parseBlocks(JSON.stringify(types));

const view = new Settings();
// init reads the whole app home, which these tests have none of
host.checking = () => true;
view.init({}, cx);
host.checking = () => false;

const words = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(words));
const has = (text) => words(view.render(cx)).includes(text);
const row = (title) => view.shown().find((r) => r.title === title);
const settle = async () => { await Promise.all(jobs.splice(0)); await view.writing; };

eq("every block is listed, with a button for the one with settings", view.shown().map((r) => [r.title, r.type, r.note]),
  [["Browser", "button", "web pages in a pane, drawn by Chrome or Chromium"], ["Clock", "info", "the time"]]);
check("the section draws", has("Blocks") && has("Clock") && has("Change"));
view.query = "cookies";
eq("a search for a setting finds its block", view.shown().map((r) => r.title), ["Browser"]);
view.query = "";

world.broken = true;
view.act(cx, row("Browser"));
await settle();
eq("a read that fails says so and opens nothing", [view.block, world.toasts.length], [null, 1]);
world.broken = false;

view.act(cx, row("Browser"));
await settle();
eq("choosing it shows its settings, without the sites", view.shown().map((r) => [r.title, r.type]), [["Browser", "pick"], ["Logins", "seg"]]);
eq("only the installed browsers", row("Browser").options.map((o) => o.label), ["Automatic", "Chromium", "Brave", "Helium"]);
check("the page draws, with a way back", has("Its own") && has("Automatic") && has("Back"));

view.act(cx, row("Browser"));
view.act(cx, view.shown().find((r) => r.title === "Helium"));
await settle();
eq("a choice is written", [file(), row("Browser").shown], [{ browser: "helium" }, "Helium"]);

row("Logins").set(cx, "primary");
await settle();
eq("all sites or a list is asked with the main browser's logins", [row("Sites")?.options.map((o) => o.label), row("Sites")?.value], [["All", "Only listed"], "listed"]);
eq("and the list with it", [row("Listed sites")?.shown, row("Listed sites")?.note], ["None", "github.com also covers its subdomains"]);
check("and draw", has("Listed sites") && has("Only listed"));
row("Sites").set(cx, "all");
await settle();
eq("all sites needs no list", [file().scope, row("Listed sites")], ["all", undefined]);
row("Sites").set(cx, "listed");
await settle();

view.act(cx, row("Listed sites"));
view.query = "GitHub.com x.org";
check("the text page draws", has("Use GitHub.com x.org") && has("Separate more than one with a comma"));
view.act(cx, view.shown()[0]);
await settle();
eq("typed sites are written", [file().sites, row("Listed sites").shown], [["github.com", "x.org"], "github.com, x.org"]);
view.act(cx, row("Listed sites"));
eq("and are there to edit the next time", view.query, "github.com, x.org");
view.query = "https://x.org/";
view.act(cx, view.shown()[0]);
await settle();
eq("a wrong one is refused and the old ones stay", [world.toasts.at(-1).title, file().sites, row("Listed sites").shown], ["Not saved", ["github.com", "x.org"], "github.com, x.org"]);

view.key({ key: "escape" }, cx);
eq("escape goes back to the list", view.shown().map((r) => r.title), ["Browser", "Clock"]);
host.props = () => ({ section: "blocks", block: "dev.dactyl.browser" });
const asked = new Settings();
host.checking = () => true;
asked.init({}, cx);
host.checking = () => false;
asked.showAsked(cx);
await Promise.all(jobs.splice(0));
eq("opened for one block, settings start on its page", [asked.block?.flavor, asked.shown().map((r) => r.title).slice(0, 2)], ["dev.dactyl.browser", ["Browser", "Logins"]]);

world.shared["dactyl.blocks"] = [];
check("no blocks, no section", !view.sections().some(([id]) => id === "blocks"));

finish();
