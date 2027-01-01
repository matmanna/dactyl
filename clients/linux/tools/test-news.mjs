// run: node clients/linux/tools/test-news.mjs
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const root = new URL("../../..", import.meta.url).pathname;
const mod = join(root, "clients/linux/mods/dactyl-whats-new");
const home = mkdtempSync(join(tmpdir(), "dactyl-news-"));
process.on("exit", () => rmSync(home, { recursive: true, force: true }));
const releases = join(home, "mods/dactyl-whats-new/releases");
const put = (version, notes) => {
  mkdirSync(join(releases, version), { recursive: true });
  writeFileSync(join(releases, version, "notes.json"), typeof notes === "string" ? notes : JSON.stringify(notes));
};
const one = (title) => ({ summary: `about ${title}`, highlights: [{ title, text: "what it does", clip: "a.webp", still: "a-still.webp", seconds: 4 }], also: ["a smaller change"] });

let store = {}, opened = [], closed = [], checking = false, zoom = 1;
globalThis.H = {
  appHome: () => home, readTextFile: async (path) => readFileSync(path, "utf8"),
  shared: (key) => store[key], setShared: (key, value) => { store[key] = value; },
  openOverlay: (o) => `o${opened.push(o)}`, closeOverlay: (id) => closed.push(id), checking: () => checking, settings: () => ({ zoom }), layoutOptions: () => ({}),
  layout: () => ({ children: [{ id: "sidebar", hidden: false, size: { px: 200 } }] }),
  exec: async (cmd, args) => (cmd === "sh" && args[1] === "echo $PPID" ? { stdout: "77\n" } : { stdout: "null" }),
};
const load = fakeHost({ "tour.js": "mods/dactyl-whats-new/tour.js" });
const news = await load("dactyl-news.js");
const { pagesOf, settingOn } = await load("tour.js");
const { compare, newestFirst, decide, parseNotes, NewsOffer, notesOf, markSeen, placeOf } = news;

eq("newest first, with other names left out", newestFirst(["0.1.0-beta.9", "notes", "0.1.0-beta.12", "0.1.0", "0.1.0-beta.10"]), ["0.1.0", "0.1.0-beta.12", "0.1.0-beta.10", "0.1.0-beta.9"]);
eq("the same version", compare("0.1.0-beta.12", "0.1.0-beta.12"), 0);
check("a patch is newer than its release", compare("1.0.1", "1.0.0") > 0);
check("numbers are compared as numbers", compare("0.10.0", "0.9.0") > 0);

const at = { newest: "0.1.0-beta.12", seen: null, first: false, wanted: true, began: null };
eq("an update from a version without this", decide(at), "offer");
eq("an update from the version before", decide({ ...at, seen: "0.1.0-beta.11" }), "offer");
eq("several versions skipped", decide({ ...at, seen: "0.1.0-beta.3" }), "offer");
eq("a version seen before", decide({ ...at, seen: "0.1.0-beta.12" }), null);
eq("a step back to an older version", decide({ ...at, seen: "0.1.0" }), null);
eq("a first install only remembers it", decide({ ...at, first: true }), "mark");
eq("the setting off only remembers it", decide({ ...at, wanted: false }), "mark");
eq("installed under a running window waits", decide({ ...at, began: "0.1.0-beta.11" }), null);
eq("and comes once the window started with it", decide({ ...at, began: "0.1.0-beta.12" }), "offer");
eq("nothing to tell", decide({ ...at, newest: undefined }), null);

eq("notes that do not parse", parseNotes("{", "1.0.0"), null);
eq("notes with nothing in them", parseNotes('{"highlights": []}', "1.0.0"), null);
eq("notes with smaller changes only", parseNotes('{"also": ["a fix"]}', "1.0.0").also, [{ text: "a fix", setting: null }]);
const linked = parseNotes(JSON.stringify({ ...one("x"), also: [{ text: "keys", setting: { section: "keyboard", find: "Move tab" } }, { text: "lost", setting: { section: "nowhere" } }] }), "1.0.0");
eq("a change's setting", linked.also.map((a) => a.setting), [{ section: "keyboard", row: null, find: "Move tab", label: "" }, null]);
eq("and how the link reads", [{ section: "terminal", label: "Open links in a browser pane" }, { section: "blocks", label: "" }].map(news.settingPath), ["Settings > Terminal > Open links in a browser pane", "Settings > Blocks"]);
eq("the card's own picture, else the first still", [{ picture: "card.webp" }, {}].map((x) => parseNotes(JSON.stringify({ ...one("x"), ...x }), "1.0.0").picture.split("/").pop()), ["card.webp", "a-still.webp"]);
eq("a picture's path", parseNotes(JSON.stringify(one("x")), "1.0.0").highlights[0].still, "mods/dactyl-whats-new/releases/1.0.0/a-still.webp");

const cx = { spawn: (fn) => fn(), timer: { after: (_ms, fn) => fn() } };
const settle = () => new Promise((done) => setTimeout(done, 60));
const start = async (first = false) => {
  opened = [];
  const offer = new NewsOffer();
  offer.start(cx, first);
  offer.resized(900, cx);
  await settle();
  return offer;
};
put("0.1.0-beta.11", one("older"));
put("0.1.0-beta.12", one("newer"));

await start(true);
eq("no card on a first install", [opened.length, store["dactyl.news.seen"]], [0, "0.1.0-beta.12"]);
await start();
eq("nor at the start after it", opened.length, 0);
store = { "dactyl.news.seen": "0.1.0-beta.10" };
const offer = await start();
eq("a card after an update", opened.map((o) => [o.kind, o.props.offer.version, o.props.offer.highlights[0].title]), [["window", "0.1.0-beta.12", "newer"]]);
eq("it stays unseen until it is answered", store["dactyl.news.seen"], "0.1.0-beta.10");
offer.resized(700, cx);
eq("it follows the window's width", [opened.map((o) => o.at.x), closed], [[784, 584], ["o1"]]);
markSeen("0.1.0-beta.12");
offer.resized(800, cx);
eq("and is not opened again once answered", opened.length, 2);
markSeen("0.1.0-beta.11");
eq("an older version does not undo it", store["dactyl.news.seen"], "0.1.0-beta.12");
await start();
eq("no card at the next start", opened.length, 0);
store = { "dactyl.news.offer": false };
await start();
eq("no card with the setting off", [opened.length, store["dactyl.news.seen"]], [0, "0.1.0-beta.12"]);
store = { "dactyl.update": { pid: "77", started: "0.1.0-beta.11" } };
await start();
eq("no card in the window that was open during the update", opened.length, 0);
store = { "dactyl.update": { pid: "12", started: "0.1.0-beta.11" } };
await start();
eq("a card in the window after it", opened.length, 1);
store = {};
checking = true;
await start();
checking = false;
eq("nothing during a check", [opened.length, store], [0, {}]);
put("0.1.0-beta.13", "{");
await start();
eq("notes that cannot be read open nothing", opened.length, 0);

const pages = pagesOf([await notesOf("0.1.0-beta.12"), await notesOf("0.1.0-beta.11")]);
eq("the newest version's pages, then earlier ones as text", pages.map((p) => [p.label, p.kind, Boolean(p.older)]), [["newer", "highlight", false], ["Also in this release", "list", false], ["0.1.0-beta.11", "list", true]]);
const link = { section: "blocks" };
eq("S opens a page's only link", [{ setting: link }, { lines: [{ setting: link }, {}] }, { lines: [{ setting: link }, { setting: link }] }, {}].map((p) => Boolean(settingOn(p))), [true, true, false, false]);
eq("no notes, no pages", pagesOf([]), []);
eq("beside a shown sidebar", placeOf(900), { x: 784, y: 100 });
zoom = 1.5;
eq("and at a larger zoom", placeOf(900), { x: 726, y: 150 });

// what ships
const real = join(mod, "releases");
rmSync(releases, { recursive: true });
cpSync(real, releases, { recursive: true });
const folders = readdirSync(real);
const shipped = newestFirst(folders);
// next holds what changed since VERSION, and becomes a version's folder at its release
const coming = folders.includes("next") ? ["next"] : [];
eq("every folder in releases/ is a version or next", folders.length, shipped.length + coming.length);
const version = readFileSync(join(root, "VERSION"), "utf8").trim();
check("no notes for a version after VERSION", shipped.every((v) => compare(v, version) <= 0), shipped);
check(`VERSION has notes: move releases/next to releases/${version}`, shipped.includes(version));
const settingsSource = readdirSync(join(root, "clients/linux/mods/dactyl-settings")).filter((f) => f.endsWith(".js"))
  .map((f) => readFileSync(join(root, "clients/linux/mods/dactyl-settings", f), "utf8")).join("\n");
const found = (s) => (s.row ? settingsSource.includes(`"${s.row}", "${s.label}"`) : !s.find || settingsSource.toLowerCase().includes(s.find.toLowerCase()));
const webpSize = (path) => {
  const b = readFileSync(path);
  const kind = b.toString("latin1", 12, 16);
  if (kind === "VP8X") return [b.readUIntLE(24, 3) + 1, b.readUIntLE(27, 3) + 1];
  if (kind === "VP8 ") return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
  const bits = b.readUInt32LE(21);
  return [(bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1];
};
let bytes = 0;
for (const v of [...shipped, ...coming]) {
  const notes = await notesOf(v);
  check(`${v} has notes`, Boolean(notes) && (v === "next" || Boolean(notes.summary)));
  const wanted = (notes?.highlights ?? []).flatMap((h) => [h.clip, h.still]).concat(notes?.picture).filter(Boolean).map((p) => p.split("/").pop());
  // next's pictures take the place of the last release's
  if (v === "next" || (v === shipped[0] && !coming.length)) {
    check(`${v} has every picture it names`, wanted.every((f) => existsSync(join(real, v, f))), wanted);
    check(`${v} has a still and a length for each clip`, notes.highlights.every((h) => !h.clip || (h.still && h.seconds)));
    if (notes.highlights.length) {
      const card = join(real, v, "card.webp");
      check(`${v} has a summary and its own card picture of 640x360`, Boolean(notes.summary) && notes.picture?.endsWith("/card.webp") && existsSync(card) && String(webpSize(card)) === "640,360");
    }
  }
  const raw = JSON.parse(readFileSync(join(real, v, "notes.json"), "utf8"));
  const settings = [...(notes?.highlights ?? []), ...(notes?.also ?? [])].map((x) => x.setting).filter(Boolean);
  eq(`${v}: every setting it links is a section`, settings.length, [...(raw.highlights ?? []), ...(raw.also ?? [])].filter((x) => x?.setting).length);
  check(`${v}: and a row or a shortcut there`, settings.every(found), settings.filter((s) => !found(s)));
  for (const f of readdirSync(join(real, v))) {
    check(`${v}/${f} is used`, f === "notes.json" || wanted.includes(f));
    bytes += statSync(join(real, v, f)).size;
  }
}
check("all of it stays under 1.5 MB", bytes < 1.5e6, bytes);
finish();
