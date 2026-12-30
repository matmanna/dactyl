// the window app writes its own views into the app home at every start, with its maker's name in them.
// this gives them Dactyl's name and icon after each start. what is inside the program itself is in setup/names.json
import { appHome, checking, readTextFile, writeTextFile } from "herdr";

const handOver = (mod) => `import { View, div } from "gpui-kit";
import { closeOverlay, props, run, checking } from "herdr";

export default class extends View {
  init(_props, cx) {
    if (checking()) return;
    cx.spawn(async () => {
      run("mod.open", { name: "${mod}" });
      closeOverlay(props()?.overlay);
    });
  }

  render() {
    return div();
  }
}
`;

// views that Dactyl has its own of
const OWN = {
  "frame/welcome/main.js": handOver("dactyl-welcome"),
  "frame/whatsnew/main.js": handOver("dactyl-whats-new"),
};

// where the name alone cannot be swapped: it would be wrong, or say who gets something. the rest is Herdr -> Dactyl
const TEXTS = {
  "frame/settings/main.js": [
    ['main: "Herdr"', 'main: "Main"'],
    ['this.group(t, "Herdr", [', 'this.group(t, "Window app", ['],
    ["`Herdr ${a.version}`", "`Window app ${a.version}`"],
    ['this.group(t, "herdr-core", [', 'this.group(t, "Server", ['],
    ["`herdr-core ${", "`Server ${"],
    ['"Update herdr-core"', '"Update the server"'],
    ["this computer's herdr-core", "this computer's server"],
    ['"Herdr\'s sound"', '"Default sound"'],
    ["Once a day: which agents", "Once a day, to the window's maker: which agents"],
    ['"What we send"', '"What is sent"'],
    ["your system and Herdr's version", "your system and the window app's version"],
  ],
  "frame/settings/release-notes.js": [["`Herdr ${", "`Window app ${"]],
  "frame/whatsnew/release-notes.js": [["`Herdr ${", "`Window app ${"]],
  "frame/feedback/main.js": [
    ["What we send: exactly this JSON", "What the window's maker gets: exactly this JSON"],
    ["helping us improve Herdr", "helping to improve the window app"],
  ],
  "frame/palette/main.js": [['main: "Herdr"', 'main: "Main"']],
  "mods/machine-add/main.js": [
    ["or installing herdr-core there). Run \\`hc machine add ${quoted}\\` in a terminal. \\`hc machine --help\\`",
      "or installing dactyl-core there). Run \\`dcore machine add ${quoted}\\` in a terminal. \\`dcore machine --help\\`"],
    ["Give herdr-core Full Disk Access there", "Give dactyl-core Full Disk Access there"],
    ["const command = `hc machine add ${shellArg(target)}`;", "const command = `dcore machine add ${shellArg(target)}`;"],
  ],
  "mods/menu/main.js": [],
  "mods/sheet-side/main.js": [['image("frame/welcome/herdr.png")', 'image("dactyl/icons/app.png")']],
  "mods/workspace-chrome/main.js": [['image("frame/welcome/herdr.png")', 'image("dactyl/icons/app.png")']],
  // the name is drawn in three of its pictures, and the logo in the icons of start and update
  "mods/win98/dialog.js": [
    ["image(`${ASSETS}/img/splash.png`)", "image(`${ASSETS}/img/clouds.png`)"],
    ["image(`${ASSETS}/img/about.png`)", 'div().flex().items_center().justify_center().text_size(u(28)).font_weight(700).child("Dactyl 98")'],
  ],
  "mods/win98/kit.js": [
    ["return image(`${ASSETS}/icons/${file}.svg`)", 'return image(name === "start" || name === "update" ? "dactyl/icons/app.png" : `${ASSETS}/icons/${file}.svg`)'],
  ],
  "mods/win98/menu.js": [['image(`${ASSETS}/img/banner${scale() === 2 ? "@2x" : ""}.png`)', "div()"]],
  "mods/win98/taskbar.js": [],
  "mods/win98/clippy.js": [],
  "mods/win98/mines.js": [],
  "mods/win98/sol.js": [],
};

export const PLACES = [...Object.keys(OWN), ...Object.keys(TEXTS)];

export function renamed(place, text) {
  if (OWN[place]) return OWN[place];
  for (const [from, to] of TEXTS[place] ?? []) text = text.replaceAll(from, to);
  return text.replace(/\bHerdr\b/g, "Dactyl");
}

// fnv-1a, 64 bits, of the text as utf-8: what installed.json holds for each file
export function mark(text) {
  let hi = 0xcbf29ce4, lo = 0x84222325;
  const eat = (byte) => {
    lo = (lo ^ byte) >>> 0;
    const low = lo * 0x1b3;
    hi = (hi * 0x1b3 + lo * 0x100 + Math.floor(low / 0x100000000)) >>> 0;
    lo = low >>> 0;
  };
  for (const char of text) {
    const c = char.codePointAt(0);
    if (c < 0x80) eat(c);
    else if (c < 0x800) { eat(0xc0 | (c >> 6)); eat(0x80 | (c & 63)); }
    else {
      if (c < 0x10000) eat(0xe0 | (c >> 12));
      else { eat(0xf0 | (c >> 18)); eat(0x80 | ((c >> 12) & 63)); }
      eat(0x80 | ((c >> 6) & 63));
      eat(0x80 | (c & 63));
    }
  }
  return [hi, lo].map((n) => n.toString(16).padStart(8, "0")).join("");
}

export async function useOwnName() {
  if (checking()) return;
  const root = appHome();
  const record = `${root}/installed.json`;
  let raw = null, installed = null;
  try {
    raw = await readTextFile(record);
    installed = JSON.parse(raw);
  } catch {}
  let marked = false;
  for (const place of PLACES) {
    try {
      const text = await readTextFile(`${root}/${place}`);
      if (text === null) continue;
      const next = renamed(place, text);
      if (next === text) continue;
      const [kind, mod, file] = place.split("/");
      if (kind === "mods") {
        // the window app keeps a changed mod as a copy at its next start, unless the record has the change.
        // a file the person changed stays theirs
        if (!installed?.[mod]?.[file] || installed[mod][file] !== mark(text)) continue;
        installed[mod][file] = mark(next);
        marked = true;
      }
      await writeTextFile(`${root}/${place}`, next, text);
    } catch {}
  }
  if (marked) try { await writeTextFile(record, `${JSON.stringify(installed, null, 2)}\n`, raw); } catch {}
}
