// run: node clients/linux/tools/test-desktop.mjs
// what is run to open a file and to show a notice, on linux and on macos
import { spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { check, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({});
const world = { platform: "linux", ran: [], code: 0 };
globalThis.H = {
  exec: async (...a) => { world.ran.push(a); return { code: world.code, stdout: "/run/x", stderr: "" }; },
  window: () => ({ platform: world.platform }), appHome: () => "/a", home: () => "/h",
};
const { openOutside, notifyOutside, testOutside, canNotifyOutside, noticeArgs, runtimeDir, MAC_OPEN } = await load("dactyl-desktop.js");
const last = () => world.ran.at(-1).slice(0, 2).flat();

await openOutside("https://example.com/a?b");
check("linux opens with xdg-open", last().join(" ") === "xdg-open https://example.com/a?b", last());
await notifyOutside({ title: "-t", body: "<b>&", level: "error" });
check("linux shows a notice with its urgency, and markup as text", last().join(" ") === "notify-send --app-name=Dactyl --icon=/a/dactyl/icons/app.png --urgency=critical -- -t &lt;b&gt;&amp;", last());
check("one with no level has no urgency", !noticeArgs({ title: "t" }).some((a) => a.startsWith("--urgency")));
const failure = (notice) => testOutside(notice).then(() => null, (e) => e.message);
check("a test notice that was shown says nothing", (await failure({ title: "t" })) === null && last()[0] === "notify-send", last());
check("linux needs notify-send", await canNotifyOutside());
world.code = 1;
check("and says when it is missing", !(await canNotifyOutside()));
check("a test notice that failed says so", (await failure({ title: "t" })) !== null);

world.platform = "macos";
await notifyOutside({ title: "-t", body: 'a "quote" & <b>', level: "error" }, "t1");
check("macos hands the text and the terminal to a script", last().join("|") === 'sh|/a/mods/dactyl-toast/notify-mac.sh|t1|t1|-t|a "quote" & <b>', last());
await notifyOutside({ title: "t" });
check("one that leads nowhere has no terminal", JSON.stringify(last().slice(2)) === '["","","t",""]', last());
check("it is not waited for", world.ran.at(-1)[2] === undefined);
world.code = 0;
check("a test notice on macos is", (await failure({ title: "t", body: "b" })) === null && last().slice(2).join("|") === "--wait|||t|b" && world.ran.at(-1)[2].timeout > 30000, last());
world.code = 3;
check("and tells that they are turned off", (await failure({ title: "t" })).includes("System Settings"));
world.code = 1;
check("or that it failed", (await failure({ title: "t" })) !== null);
check("macos can always show one", await canNotifyOutside());
await openOutside("file:///tmp/a%20b.txt");
check("a file address is opened as its path", last()[0] === "sh" && last().at(-1) === "/tmp/a b.txt", last());

const dir = mkdtempSync(join(tmpdir(), "desktop-"));
process.on("exit", () => rmSync(dir, { recursive: true, force: true }));
mkdirSync(join(dir, "bin"));
writeFileSync(join(dir, "bin", "open"), '#!/bin/sh\nprintf "%s|" "$@"\n');
writeFileSync(join(dir, "notes.txt"), "");
writeFileSync(join(dir, "run.sh"), "");
for (const f of ["bin/open", "run.sh"]) chmodSync(join(dir, f), 0o755);
const opened = (target) => spawnSync("/bin/sh", ["-c", MAC_OPEN, "sh", target], { env: { PATH: `${join(dir, "bin")}:/usr/bin:/bin` }, encoding: "utf8" }).stdout;
check("macos opens a link", opened("https://example.com/x.command") === "https://example.com/x.command|");
check("a text file", opened(join(dir, "notes.txt")) === `${join(dir, "notes.txt")}|`);
check("and a folder", opened(dir) === `${dir}|`);
check("it shows a program where it is instead of running it", opened(join(dir, "run.sh")) === `-R|${join(dir, "run.sh")}|`);
check("and an app or a script by its name", ["/x/A.app", "/x/a.command", "/x/a.terminal"].every((f) => opened(f) === `-R|${f}|`));

const folder = async (env) => {
  await runtimeDir();
  return spawnSync("/bin/sh", world.ran.at(-1)[1], { env: { PATH: "/usr/bin:/bin", HOME: "/h", ...env }, encoding: "utf8" }).stdout;
};
check("the runtime folder that is set", (await folder({ XDG_RUNTIME_DIR: "/r" })) === "/r");
writeFileSync(join(dir, "bin", "id"), "#!/bin/sh\necho 987654\n");
chmodSync(join(dir, "bin", "id"), 0o755);
const none = { PATH: `${join(dir, "bin")}:/usr/bin:/bin` };
check("beside the state with none", (await folder(none)) === "/h/.local/state/dactyl/run");
check("and where the state is moved to", (await folder({ ...none, XDG_STATE_HOME: "/s" })) === "/s/dactyl/run");
finish();
