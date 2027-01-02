// run: node clients/linux/tools/test-notify.mjs
// a notification's title comes from whatever a terminal program sent
import { register } from "node:module";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const shared = new URL("../shared/", import.meta.url).href;
const stub = (source) => `data:text/javascript,${encodeURIComponent(source)}`;
const herdr = `export const props = () => globalThis.shown, window = () => ({ active: globalThis.front === true, visible: globalThis.front === true, platform: globalThis.platform }),
  exec = async (cmd, args) => { globalThis.ran.push([cmd, args]); if (globalThis.missing) throw new Error("not installed"); return { code: 0 }; }, appHome = () => "/app", home = () => "/h", readTextFile = async () => null, writeTextFile = async () => {}, checking = () => false,
  closeOverlay = () => { globalThis.closed = (globalThis.closed ?? 0) + 1; }, notify = (n) => { globalThis.told.push(n); }, run = () => {}, layout = () => ({}), theme = () => ({}), nextCommand = () => {}, terminals = () => globalThis.terms ?? [],
  settings = () => ({}), spaces = () => [], panes = () => [], agents = () => [], shared = (k) => (k === "dactyl.notify" ? globalThis.prefs : globalThis.kept[k]), setShared = (k, v) => { globalThis.kept[k] = v; }, layoutOptions = () => ({});`;
const stubs = {
  herdr: stub(herdr),
  "gpui-kit": stub("export class View {} export const div = () => {}, image = () => {}, svg = () => {};"),
  "gpui-base": stub("export const v_flex = () => {}, h_flex = () => {};"),
  "./dactyl-status.js": `${shared}dactyl-status.js`,
  "./dactyl-notice.js": `${shared}dactyl-notice.js`,
  "./dactyl-missed.js": `${shared}dactyl-missed.js`,
  "./dactyl-welcome.js": stub(`export const WELCOME = "dactyl-welcome";`),
  "./dactyl-look.js": `${shared}dactyl-look.js`, "./dactyl-desktop.js": `${shared}dactyl-desktop.js`,
  "./dactyl-icons.js": stub("export const deck = () => {}, paneProgram = () => {}, tabLabel = () => {}, watchUserPrograms = () => {};"),
};
register(stub(`const stubs = ${JSON.stringify(stubs)};
export const resolve = (name, context, next) => (stubs[name] ? { url: stubs[name], shortCircuit: true } : next(name, context));`));

const { default: Toast } = await import("../mods/dactyl-toast/main.js");
globalThis.told = [];
globalThis.kept = {};
globalThis.ran = [];
globalThis.shown = { title: "--icon=/etc/passwd", body: "-h", level: "info" };
new Toast().init({}, {});
const [cmd, args] = globalThis.ran[0];
const end = args.indexOf("--");
const ok = cmd === "notify-send" && end > 0 && args.indexOf("--icon=/etc/passwd") > end && args.indexOf("-h") > end;
console.log(`${"a title starting with - is not an option".padEnd(62)}${ok ? "yes" : `NO  ${JSON.stringify(args)}`}`);

const { kindOf, wanted } = await import("../shared/dactyl-notice.js");
let bad = ok ? 0 : 1;
const check = (name, got) => { console.log(`${name.padEnd(62)}${got ? "yes" : "NO"}`); if (!got) bad++; };
globalThis.ran = [];
globalThis.shown = { title: "a", body: '<img src="http://x.test/a"> &amp; <b>b</b>', level: "info" };
new Toast().init({}, {});
check("markup in a body is shown as text", globalThis.ran[0][1].at(-1) === '&lt;img src="http://x.test/a"&gt; &amp;amp; &lt;b&gt;b&lt;/b&gt;');
const focus = { name: "agent.focus", args: { terminal: "t1" } };
check("an agent's notice says what happened", [
  kindOf({ action: focus, level: "error" }, { state: "blocked" }), kindOf({ action: focus, level: "info" }, { state: "done" }),
  kindOf({ action: focus, level: "info" }, null), kindOf({ level: "error" }, null)].join() === "needs,done,done,");
check("each kind and place can be turned off alone", !wanted({ done: false }, "done", true) && wanted({ done: false }, "needs", true)
  && !wanted({ desktop: false }, "needs", true) && wanted({ desktop: false }, "needs", false) && !wanted({ window: false }, "needs", false));
check("other messages are always shown", wanted({ needs: false, done: false, desktop: false, window: false }, null, true));
globalThis.ran = [];
globalThis.prefs = { done: false };
globalThis.shown = { title: "Claude Code finished", level: "info", action: focus };
new Toast().init({}, {});
check("a turned off notice sends nothing", globalThis.ran.length === 0);
globalThis.ran = [];
globalThis.prefs = {};
new Toast().init({}, {});
const [shell, argv] = globalThis.ran[0];
check("a notice that leads somewhere waits for the click", shell === "sh" && argv.slice(0, 4).join() === `/app/mods/dactyl-toast/notify.sh,t1,agent.focus,{"terminal":"t1"}`
  && argv.indexOf("--") > 3);

// a computer without notify-send
const { findDesktop, noDesktop, showMissed, closeAnswered, answered } = await import("../shared/dactyl-missed.js");
const missed = () => globalThis.kept["dactyl.notices.missed"] ?? [];
await findDesktop();
check("a notice the desktop can show is not kept", !noDesktop() && missed().length === 0);
globalThis.missing = true;
await findDesktop();
globalThis.ran = [];
globalThis.closed = 0;
const post = (notice) => { globalThis.shown = notice; new Toast().init({}, {}); };
post({ title: "First", level: "info" });
post({ title: "Old", level: "info", action: focus });
post({ title: "New", level: "error", action: focus });
check("without one it is kept, the newest of each agent", missed().map((n) => n.title).join() === "First,New" && globalThis.closed === 3 && !globalThis.ran.length);
globalThis.prefs = { window: false };
post({ title: "Off", level: "error", action: { name: "agent.focus", args: { terminal: "t2" } } });
check("unless notices in the window are off", !missed().some((n) => n.title === "Off"));
showMissed();
check("they wait while the window is in the back", globalThis.told.length === 0 && missed().length === 2);
globalThis.front = true;
showMissed();
showMissed();
check("and are shown once when it is in front", globalThis.told.map((n) => n.title).join() === "First,New" && missed().length === 0
  && globalThis.told[1].action.name === "agent.focus");
// a question that is over takes its notices back
const asking = () => globalThis.kept["dactyl.notices.asking"] ?? [];
const drops = () => globalThis.ran.filter(([, a]) => a[1] === "--drop").map(([, a]) => a[2]).join();
const says = (state) => [{ address: "t1", report: state && { state, app: "omp" } }];
const ask = { title: "omp needs you", level: "warning", action: focus };
globalThis.prefs = {};
globalThis.front = false;
globalThis.terms = says("blocked");
await new Promise((done) => setTimeout(done, 200));
post(ask);
check("a question kept for later knows it is one", missed()[0].asks === "t1");
globalThis.terms = says("working");
globalThis.front = true;
globalThis.told = [];
showMissed();
check("and is not shown once it is answered", globalThis.told.length === 0 && missed().length === 0);
globalThis.front = false;
globalThis.terms = says("blocked");
await new Promise((done) => setTimeout(done, 200));
post(ask);
globalThis.front = true;
globalThis.told = [];
showMissed();
check("one still asked is shown", globalThis.told.length === 1);
globalThis.front = false;
globalThis.missing = false;
await findDesktop();
await new Promise((done) => setTimeout(done, 200));
globalThis.ran = [];
post(ask);
closeAnswered();
check("a desktop notice stays while the question does", asking().join() === "t1" && drops() === "");
globalThis.terms = [];
closeAnswered();
check("and while the window lists no terminal at all", asking().join() === "t1" && drops() === "");
check("an unlisted terminal of another machine says nothing", !answered("studio/t1", says("done")) && answered("t9", says("blocked")));
globalThis.terms = says("done");
closeAnswered();
closeAnswered();
check("it is taken back once, when the program reports something else", asking().length === 0 && drops() === "t1");
globalThis.terms = says("blocked");
await new Promise((done) => setTimeout(done, 200));
globalThis.ran = [];
post(ask);
globalThis.terms = says(null);
closeAnswered();
check("and when the program ends", drops() === "t1");
globalThis.terms = says("blocked");
await new Promise((done) => setTimeout(done, 200));
post(ask);
globalThis.terms = says("done");
await new Promise((done) => setTimeout(done, 200));
globalThis.ran = [];
post({ title: "omp finished", level: "info", action: focus });
closeAnswered();
check("a newer notice in its place is left alone", asking().length === 0 && drops() === "");
globalThis.platform = "macos";
globalThis.terms = says("blocked");
await new Promise((done) => setTimeout(done, 200));
globalThis.ran = [];
post(ask);
globalThis.terms = says("working");
const from = Date.now() / 1000;
closeAnswered();
const [, mac] = globalThis.ran.at(-1);
check("macos: it is taken back by its terminal, up to that moment", mac.slice(0, 3).join() === "/app/mods/dactyl-toast/notify-mac.sh,--drop,t1"
  && Number(mac[3]) >= from && Number(mac[3]) <= Date.now() / 1000);
globalThis.platform = undefined;
globalThis.missing = false;
await findDesktop();
check("installing notify-send is noticed at the next start", !noDesktop());

// notify.sh itself, with stand-ins for notify-send and herdr-app
const home = mkdtempSync(join(tmpdir(), "dn-"));
const script = join(home, "mods/dactyl-toast/notify.sh");
mkdirSync(join(home, "mods/dactyl-toast"), { recursive: true });
copyFileSync(new URL("../mods/dactyl-toast/notify.sh", import.meta.url), script);
mkdirSync(join(home, "mods/dactyl-raise"));
copyFileSync(new URL("../mods/dactyl-raise/raise.sh", import.meta.url), join(home, "mods/dactyl-raise/raise.sh"));
const stubbed = (name, body) => { writeFileSync(join(home, name), `#!/bin/sh\n${body}\n`); chmodSync(join(home, name), 0o755); };
stubbed("notify-send", `[ "$1" != --help ] || { echo --action; exit; }\necho 7\n[ "$CLICK" != yes ] || echo default`);
stubbed("herdr-app", `echo "$@" >>"${home}/ran"`);
for (const name of ["swaymsg", "hyprctl"]) stubbed(name, `echo ${name} "$@" >>"${home}/ran"`);
stubbed("niri", `[ "$2" = --json ] && { echo '[{"id":4,"pid":1},{"id":9,"pid":42}]'; exit; }\necho niri "$@" >>"${home}/ran"`);
const wait = (click, env = {}) => {
  writeFileSync(join(home, "ran"), "");
  execFileSync("sh", [script, "--wait", join(home, "herdr-app"), "t1", "agent.focus", '{"terminal":"t1"}', "--", "title"],
    { env: { PATH: `${home}:${process.env.PATH}`, CLICK: click, ...env } });
  return readFileSync(join(home, "ran"), "utf8");
};
check("a click raises the window and opens the agent", wait("yes") === 'do mod.open --name dactyl-raise\ndo agent.focus {"terminal":"t1"}\n');
check("a closed or expired notice opens nothing", wait("no") === "");
stubbed("gdbus", `echo "$@" >>"${home}/closed"`);
mkdirSync(join(home, "dactyl/notify"), { recursive: true });
const held = spawn("sh", ["-c", "sleep 30; :", "notify-send"]);
writeFileSync(join(home, "id"), "7\n");
writeFileSync(join(home, "dactyl/notify/t1"), `${held.pid} ${join(home, "id")}\n`);
const gone = new Promise((done) => held.on("exit", (_code, signal) => done(signal)));
spawnSync("sh", [script, "--drop", "t1"], { env: { PATH: `${home}:${process.env.PATH}` } });
check("a drop ends the wait and closes the notification", await gone === "SIGTERM" && readFileSync(join(home, "closed"), "utf8").trim().endsWith("CloseNotification 7")
  && !existsSync(join(home, "dactyl/notify/t1")));
const asked = (env) => wait("yes", { DACTYL_WINDOW_PID: "42", ...env }).split("\n")[1];
check("sway, hyprland and niri are asked to focus the window", asked({ SWAYSOCK: "s" }) === "swaymsg [pid=42] focus"
  && asked({ HYPRLAND_INSTANCE_SIGNATURE: "h" }) === "hyprctl dispatch focuswindow pid:42" && asked({ NIRI_SOCKET: "n" }) === "niri msg action focus-window --id 9");

// the same on macos, with stand-ins for Dactyl's notifier and osascript
const macScript = join(home, "mods/dactyl-toast/notify-mac.sh");
copyFileSync(new URL("../mods/dactyl-toast/notify-mac.sh", import.meta.url), macScript);
stubbed("osascript", `printf '%s|' osascript "$@" >>"${home}/ran"`);
const program = "share/dactyl/notifier/Dactyl.app/Contents/MacOS/Dactyl";
let ended;
const onMac = (code) => {
  writeFileSync(join(home, "ran"), "");
  rmSync(join(home, "share"), { recursive: true, force: true });
  if (code !== null) {
    mkdirSync(join(home, program, ".."), { recursive: true });
    stubbed(program, `printf '%s|' "$@" >>"${home}/ran"\nexit ${code}`);
  }
  ended = spawnSync("sh", [macScript, "--wait", "t1", "t1", "-title", 'a "q"'], { env: { PATH: `${home}:${process.env.PATH}`, XDG_DATA_HOME: join(home, "share") } }).status;
  return readFileSync(join(home, "ran"), "utf8");
};
const posted = `post|t1|-title|a "q"|${home}|t1|`;
check("macos: Dactyl's own app shows it and knows the terminal", onMac(0) === posted);
writeFileSync(join(home, "ran"), "");
spawnSync("sh", [macScript, "--drop", "t1", "12.5"], { env: { PATH: `${home}:${process.env.PATH}`, XDG_DATA_HOME: join(home, "share") } });
check("macos: a drop asks Dactyl's app to remove it", readFileSync(join(home, "ran"), "utf8") === "remove|t1|12.5|");
rmSync(join(home, "share"), { recursive: true });
check("macos: and does nothing without that app", spawnSync("sh", [macScript, "--drop", "t1", "12.5"], { env: { PATH: `${home}:${process.env.PATH}`, XDG_DATA_HOME: join(home, "share") } }).status === 0);
check("macos: osascript shows it when that fails", onMac(1).startsWith(`${posted}osascript|-e|`) && onMac(1).endsWith('|--|-title|a "q"|'));
check("macos: and when that app is not there", onMac(null).startsWith("osascript|-e|"));
check("macos: a person who said no sees nothing, and the script tells", onMac(3) === posted && ended === 3, ended);
stubbed("osascript", "exit 1");
onMac(1);
check("macos: it fails when osascript does too", ended === 1, ended);
rmSync(home, { recursive: true, force: true });
process.exit(bad ? 1 : 0);
