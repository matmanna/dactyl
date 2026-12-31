// run: node clients/linux/tools/test-names.mjs [app home]
// with the home of a window app that has just started without Dactyl's layout, its own files are checked too
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "names.js": "mods/dactyl-topbar/names.js" });
const files = {};
globalThis.H = {
  checking: () => false, appHome: () => "/home",
  readTextFile: async (p) => files[p] ?? null,
  writeTextFile: async (p, text, before) => {
    if (files[p] !== before) throw new Error("changed");
    files[p] = text;
  },
};
const { PLACES, mark, renamed, useOwnName } = await load("names.js");

eq("the record's hash of a file", mark('{ "place": "none" }\n'), "433fbf9dfa3e359a");
const slow = (text) => {
  let h = 0xcbf29ce484222325n;
  for (const b of new TextEncoder().encode(text)) h = ((h ^ BigInt(b)) * 0x100000001b3n) & 0xffffffffffffffffn;
  return h.toString(16).padStart(16, "0");
};
for (const text of ["", "a", "\u00e9 \u2026 \u{1f411}", "x".repeat(5000)]) eq(`and of ${text.length} characters`, mark(text), slow(text));

eq("the name is swapped", renamed("mods/menu/main.js", '"Use Herdr right-click menu"'), '"Use Dactyl right-click menu"');
eq("code is not", renamed("mods/menu/main.js", "comingFromHerdr(); HERDR_X; term.labels['herdr.x']"), "comingFromHerdr(); HERDR_X; term.labels['herdr.x']");
check("who gets the usage data stays said", renamed("frame/settings/main.js", "Once a day: which agents").includes("to the window's maker"));

const menu = 'child("Use Herdr menu")', dialog = 'child("Quit Herdr")', mine = 'child("Herdr, my way")';
Object.assign(files, {
  "/home/frame/palette/main.js": '"Quit Herdr"', "/home/frame/welcome/main.js": '"Welcome to Herdr"', "/home/mods/menu/main.js": menu, "/home/mods/win98/dialog.js": dialog, "/home/mods/win98/sol.js": mine,
  "/home/installed.json": JSON.stringify({ menu: { "main.js": mark(menu), "mod.json": "1" }, win98: { "dialog.js": mark(dialog), "sol.js": mark("as shipped") } }),
});
await useOwnName();
eq("a view gets the name", files["/home/frame/palette/main.js"], '"Quit Dactyl"');
check("the maker's welcome opens Dactyl's", files["/home/frame/welcome/main.js"].includes('name: "dactyl-welcome"'));
eq("a mod gets it", files["/home/mods/menu/main.js"], 'child("Use Dactyl menu")');
eq("a mod the person changed is left", files["/home/mods/win98/sol.js"], mine);
const record = JSON.parse(files["/home/installed.json"]);
eq("the record has the changed mods, so no copy of them is kept", [record.menu["main.js"], record.win98["dialog.js"]], [mark('child("Use Dactyl menu")'), mark('child("Quit Dactyl")')]);
eq("and the rest as it was", [record.menu["mod.json"], record.win98["sol.js"]], ["1", mark("as shipped")]);
const before = JSON.stringify(files);
await useOwnName();
eq("a second run changes nothing", JSON.stringify(files), before);

const { texts, pictures } = JSON.parse(readFileSync(new URL("../setup/names.json", import.meta.url), "utf8"));
const size = (text) => Buffer.byteLength(text);
// one button installs herdr-core, and says so
check("no new text in the program has the name", texts.every((e) => !/herdr/i.test(e.new.replace(/HERDR_APP_BENCH|^Set up herdr-core/, ""))));
check("none is longer than the old one", texts.every((e) => size(e.new) <= size(e.old)));
const code = Object.fromEntries(texts.filter((e) => e.code).map((e) => [e.old, e.new]));
for (const e of texts.filter((e) => e.tail)) {
  const end = e.old.slice(-e.tail);
  check(`its end is in the code: ${e.new}`, size(e.new) === size(e.old) && e.new.endsWith(code[end] ?? end));
}

for (const e of pictures) {
  const png = readFileSync(new URL(`../assets/${e.new}`, import.meta.url));
  eq(`${e.new} is the one in the table`, createHash("sha256").update(png).digest("hex"), e.sha256);
  check(`${e.new} fits in the old one's place, with a chunk after it`, png.length + 12 <= e.size);
}

const home = process.argv[2];
if (home) for (const place of PLACES) {
  const text = readFileSync(`${home}/${place}`, "utf8");
  const [kind, mod, file] = place.split("/");
  if (kind === "mods") eq(`${place} is as shipped`, JSON.parse(readFileSync(`${home}/installed.json`, "utf8"))[mod][file], mark(text));
  check(`${place} changes`, renamed(place, text) !== text);
}
finish();
