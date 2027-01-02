// run: node clients/linux/tools/test-web.mjs
// what the window does with the command line's answer about a link: focus a pane, start one, or leave it to the system's browser
import { readFileSync } from "node:fs";
import { check, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "link.js": "mods/dactyl-links/link.js" });
const world = { shared: {}, ran: [], calls: [], toasts: [], copied: [], terminals: [], reply: null, code: 0, remote: false, checking: false };
const starts = (url) => ({ open: "pane", argv: ["/b/dactyl-browser", url], title: "Browser" });
const browser = { flavor: "dev.dactyl.browser", title: "Browser", reason: null };
globalThis.H = {
  exec: async (command, args) => {
    world.calls.push([command, ...args].filter((a) => !/\/rex$|^-B$|^python3$/.test(a)).join(" "));
    const reply = world.reply ?? starts(args.at(-2));
    return world.code ? { code: world.code, stdout: "", stderr: "Error: no page is open in this tab\n" } : { code: 0, stdout: typeof reply === "string" ? reply : JSON.stringify(reply), stderr: "" };
  },
  run: (...a) => world.ran.push(a),
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; },
  panes: () => [{ pane: "p1", terminal: "t1", tab: "tb", focused: true }, { pane: "p2", terminal: "t2", tab: "tb" }, { pane: "p3", terminal: "t3", tab: "other" }],
  spaces: () => [{ id: "s", active: true, machine: world.remote ? "box" : null, tabs: [{ id: "tb", active: true }, { id: "other" }] }],
  terminals: () => world.terminals, notify: (n) => { world.toasts.push(n); return "id"; },
  readTextFile: async () => null, appHome: () => "/a", home: () => "/h", checking: () => world.checking,
};
const { openInBrowser, startBrowser, pageCommand, pageDevtools, pageTool } = await load("dactyl-web.js");
const { isBrowser, pageState } = await load("dactyl-bar.js");
const { asBlock, tabLabel } = await load("dactyl-icons.js");
const reset = () => { Object.assign(world, { ran: [], calls: [], toasts: [], copied: [], reply: null, code: 0 }); };

check("a pane is the browser by its process name", isBrowser({ foreground: { name: "dactyl-browser" } }));
check("or by what it was started with", isBrowser({ argv: ["/x/clients/linux/browser/dactyl-browser", "https://a"] }));
check("or by its script, where the process has the interpreter's name", isBrowser({ foreground: { name: "Python", argv: ["python3", "/x/dactyl-browser"] }, argv: ["zsh"] }));
check("or by a shell that was given it", isBrowser({ argv: ["/usr/bin/zsh", "-ic", '"$@"; exec zsh', "zsh", "/x/dactyl-browser", "https://a"] }));
check("an editor with that file is not", [{ foreground: { name: "vim", argv: ["vim", "/x/dactyl-browser"] } }, { argv: ["vim", "/x/dactyl-browser"] }].every((t) => !isBrowser(t) && pageState(t) === null));
check("a file of that name in an editor is not", !isBrowser({ foreground: { name: "vi", argv: ["vi", "-R", "/x/dactyl-browser"] }, argv: ["zsh"] }));
check("a shell is not", !isBrowser({ foreground: { name: "zsh" }, argv: ["zsh"] }) && !isBrowser(null));

const paged = (label, more) => pageState({ pid: 5, labels: { "dactyl.page": label }, ...more });
check("a program says its page is loading, then ready", paged("loading 5") === "loading" && paged("ready 9", { foreground: { pid: 9 } }) === "ready");
check("what it said ends with the program", paged("loading 9", { foreground: { pid: 5 } }) === null);
check("dactyl's browser shows a page before it says so", pageState({ pid: 5, foreground: { name: "dactyl-browser", pid: 5 } }) === "ready");
check("a pane whose program ended shows none", pageState({ state: "finished", pid: 5, argv: ["/x/dactyl-browser"], labels: { "dactyl.page": "ready 5" } }) === null
  && pageState({ state: "live", pid: 5, argv: ["/x/dactyl-browser"] }) === "ready");
check("a pane that is not listed yet is no page", asBlock({ terminal: "t77", program: { key: "program", name: "sh" } }).page === undefined);
check("a shell shows none", pageState({ pid: 5, labels: {} }) === null && pageState(null) === null);

world.terminals = [{ address: "t2", pid: 5, labels: { "dactyl.page": "loading 5", "dactyl.block": "Reader" } }];
const reader = { pane: "p2", terminal: "t2", title: "Release notes", cwd: "/h/x", program: { key: "program", name: "python3" } };
check("any program's page pane has the page's title and its state", asBlock(reader).program.name === "Release notes" && asBlock(reader).page === "loading", asBlock(reader));
check("and so does its tab", tabLabel({ name: "python3" }, reader) === "Release notes");
world.terminals = [];

world.shared["dactyl.blocks"] = [];
check("a window without blocks leaves links to the caller", (await openInBrowser("http://localhost:3000")) === false && world.calls.length === 0, world.calls);
delete world.shared["dactyl.blocks"];
check("before the list is known, the command line is asked", (await openInBrowser("http://localhost:3000")) === true && world.ran[0][0] === "pane.split", world.ran);
reset();

world.shared["dactyl.blocks"] = [browser];
check("with none open, a pane is split off the focused pane", (await openInBrowser("http://localhost:3000")) === true
  && world.ran.length === 1 && world.ran[0][0] === "pane.split" && world.ran[0][1].pane === "p1", world.ran);
check("running what the command line named", JSON.stringify(world.ran[0][1].argv) === '["/b/dactyl-browser","http://localhost:3000"]', world.ran);
check("which was told the terminals of that tab only", world.calls.length === 1 && world.calls[0].endsWith("open http://localhost:3000 --among=t1,t2"), world.calls);

reset();
world.reply = { open: "taken", terminal: "t2" };
check("a pane that took the page is focused, with no new one", (await openInBrowser("http://localhost:3000")) === true
  && world.ran.length === 1 && world.ran[0][0] === "pane.focus" && world.ran[0][1].pane === "p2", world.ran);

reset();
world.reply = { open: "outside" };
check("a page for the person's own browser goes to the caller", (await openInBrowser("https://a.dev")) === false && !world.ran.length && !world.toasts.length, world);
world.reply = { open: "outside", problem: "surf was not found on this computer" };
check("and a missing program is named", (await openInBrowser("https://a.dev")) === false && world.toasts[0]?.body === world.reply.problem, world.toasts);

reset();
world.code = 1;
check("a failed command leaves the link to the caller", (await openInBrowser("bad")) === false && world.ran.length === 0, world.ran);

reset();
world.reply = { open: "pane", argv: ["/usr/bin/surf"], title: "surf" };
check("open browser starts the chosen program where it is asked to", (await startBrowser({ place: "tab" })) === null
  && world.calls[0].endsWith("open --among=") && world.calls[1].endsWith("window new -s s --shell none --cwd /h --focus -- /usr/bin/surf") && !world.ran.length, world);
reset();
world.reply = { open: "pane", argv: ["/usr/bin/surf"], title: "surf" };
await startBrowser({ pane: "p1" });
check("a split is the window's, which starts no shell for it", world.ran[0][0] === "pane.split" && world.calls.length === 1, world);

const cx = { write_to_clipboard: (text) => world.copied.push(text) };
reset();
world.reply = "https://a.dev/x\n";
await pageCommand("address", cx);
check("the page's address is copied", world.copied[0] === "https://a.dev/x" && world.calls[0].endsWith("page address --among=t1,t2"), world);
reset();
await pageCommand("reload", cx);
check("a reload says nothing", world.calls[0].endsWith("page reload --among=t1,t2") && !world.toasts.length, world);
world.code = 3;
await pageCommand("reload", cx);
check("with no page open, it says so", world.toasts[0]?.title === "Page not reloaded" && world.toasts[0].body === "No page is open in this tab", world.toasts);

reset();
await pageTool("pick");
check("a page tool is started in the pane, which hands on what it finds", world.calls[0].endsWith("page pick --send --among=t1,t2") && !world.toasts.length, world);
reset();
await pageTool("screenshot", ["--full"]);
check("the full page is asked for", world.calls[0].endsWith("page screenshot --full --send --among=t1,t2"), world.calls);
world.code = 3;
await pageTool("tool", ["links"]);
check("a tool with no page says so", world.toasts[0]?.title === "Page tool not started" && world.toasts[0].body === "No page is open in this tab", world.toasts);

reset();
await pageDevtools();
check("devtools are for the focused pane's page, else the first in its tab", world.calls[0].endsWith("page devtools --focus --among=t1,t2") && !world.toasts.length, world);
reset();
await pageDevtools("p3");
check("or for the pane whose menu asked", world.calls[0].endsWith("page devtools --focus --among=t3"), world.calls);
world.code = 3;
await pageDevtools();
check("and with no page they say so", world.toasts[0]?.title === "Devtools not opened" && world.toasts[0].body === "No page is open in this tab", world.toasts);

reset();
world.remote = true;
await pageTool("pick");
await pageCommand("reload", {});
check("pages of a session on another machine are not looked for here", !world.calls.length && world.toasts.map((n) => n.title).join() === "No element picked,Page not reloaded", world);

reset();
world.remote = true;
check("and a link in a session on another machine", (await openInBrowser("http://localhost:3000")) === false);
world.remote = false;
world.checking = true;
check("nothing is run while the app checks a mod", (await openInBrowser("http://localhost:3000")) === false);
world.checking = false;

const { handleLink } = await load("link.js");
const rules = JSON.parse(readFileSync(new URL("../mods/dactyl-links/mod.json", import.meta.url), "utf8")).link_handlers;
check("the links mod asks for web links only", rules.length === 1 && rules[0].kind === "url"
  && new RegExp(rules[0].pattern).test("https://a.dev/x") && !new RegExp(rules[0].pattern).test("mailto:a@b.dev"), rules);
for (const name of ["dactyl", "dactyl-glass", "dactyl-frost"]) {
  const layout = JSON.parse(readFileSync(new URL(`../layout/${name}.json`, import.meta.url), "utf8"));
  check(`the ${name} layout sends link clicks to it`, layout.link_handlers?.includes("dactyl-links"), layout.link_handlers);
}
reset();
world.reply = { open: "taken", terminal: "t3" };
const click = (pane) => handleLink({ link: { kind: "url", raw: "https://a.dev/x", url: "https://a.dev/x" }, source: { terminal: "t", machine: null, cwd: null, pane, tab: null, space: null } });
check("a clicked link goes to the page pane in the clicked pane's tab", (await click("p3")) === "handled"
  && world.calls.at(-1).endsWith("open https://a.dev/x --among=t3") && world.ran[0][1].pane === "p3", [world.calls, world.ran]);
reset();
check("with none in that tab, one is split off the clicked pane", (await click("p2")) === "handled"
  && world.ran.length === 1 && world.ran[0][0] === "pane.split" && world.ran[0][1].pane === "p2", world.ran);
world.reply = { open: "outside" };
check("a link for the person's own browser is passed on", (await click("p2")) === "pass");
check("a file is passed on", (await handleLink({ link: { kind: "file", raw: "a.png", path: "/a.png" }, source: {} })) === "pass");

finish();
