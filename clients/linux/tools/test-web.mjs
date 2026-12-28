// run: node clients/linux/tools/test-web.mjs
// where a link goes: the browser pane in the shown tab, a new one, or the system's browser
import { check, fakeHost, finish } from "./harness.mjs";

const load = fakeHost();
const world = { shared: {}, ran: [], calls: [], terminals: [], takes: true, remote: false, checking: false };
const browser = { flavor: "dev.dactyl.browser", title: "Browser", reason: null };
globalThis.H = {
  exec: async (command, args) => {
    world.calls.push([command, ...args].filter((a) => !/\/rex$|^-B$|^python3$/.test(a)).join(" "));
    if (args.includes("--print")) return args.includes("bad") ? { code: 1, stdout: "", stderr: "no" } : { code: 0, stdout: JSON.stringify({ argv: ["/b/dactyl-browser", args.at(-2)] }), stderr: "" };
    return { code: world.takes ? 0 : 3, stdout: "", stderr: "" };
  },
  run: (...a) => world.ran.push(a),
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; },
  panes: () => [{ pane: "p1", terminal: "t1", tab: "tb", focused: true }, { pane: "p2", terminal: "t2", tab: "tb" }, { pane: "p3", terminal: "t3", tab: "other" }],
  spaces: () => [{ id: "s", active: true, machine: world.remote ? "box" : null, tabs: [{ id: "tb", active: true }, { id: "other" }] }],
  terminals: () => world.terminals,
  readTextFile: async () => null, appHome: () => "/a", home: () => "/h", checking: () => world.checking,
};
const { openInBrowser } = await load("dactyl-web.js");
const { isBrowser } = await load("dactyl-bar.js");
const reset = () => { world.ran = []; world.calls = []; };

check("a pane is the browser by its process name", isBrowser({ foreground: { name: "dactyl-browser" } }));
check("or by what it was started with", isBrowser({ argv: ["/x/clients/linux/browser/dactyl-browser", "https://a"] }));
check("a shell is not", !isBrowser({ foreground: { name: "zsh" }, argv: ["zsh"] }) && !isBrowser(null));

check("without the browser in the list, the caller opens it", (await openInBrowser("http://localhost:3000")) === false && world.calls.length === 0, world.calls);

world.shared["dactyl.blocks"] = [browser];
check("with none open, a browser pane is split off the focused pane", (await openInBrowser("http://localhost:3000")) === true
  && world.ran.length === 1 && world.ran[0][0] === "pane.split" && world.ran[0][1].pane === "p1", world.ran);
check("running the browser with the address", JSON.stringify(world.ran[0][1]).includes("http://localhost:3000"), world.ran);

reset();
world.terminals = [{ address: "t2", pid: 41, foreground: { name: "dactyl-browser" } }, { address: "t3", pid: 42, foreground: { name: "dactyl-browser" } }];
check("a browser in the shown tab takes the page", (await openInBrowser("http://localhost:3000")) === true
  && world.calls.at(-1) === "/b/dactyl-browser open --to 41 http://localhost:3000", world.calls);
check("and is focused, with no new pane", world.ran.length === 1 && world.ran[0][0] === "pane.focus" && world.ran[0][1].pane === "p2", world.ran);

reset();
world.terminals = [{ address: "t2", pid: 7, foreground: { name: "dactyl-browser", pid: 77 } }];
await openInBrowser("http://localhost:3000");
check("one started from a shell is reached by its own process", world.calls.at(-1) === "/b/dactyl-browser open --to 77 http://localhost:3000", world.calls);

reset();
world.takes = false;
check("one that does not answer is passed over for a new pane", (await openInBrowser("http://localhost:3000")) === true && world.ran[0]?.[0] === "pane.split", world.ran);

reset();
check("an address the browser refuses goes to the caller", (await openInBrowser("bad")) === false && world.ran.length === 0, world.ran);

world.shared["dactyl.links.pane"] = false;
check("so does every link when the setting is off", (await openInBrowser("http://localhost:3000")) === false);
world.shared["dactyl.links.pane"] = true;
world.remote = true;
check("and a link in a session on another machine", (await openInBrowser("http://localhost:3000")) === false);
world.remote = false;
world.checking = true;
check("nothing is run while the app checks a mod", (await openInBrowser("http://localhost:3000")) === false);

finish();
