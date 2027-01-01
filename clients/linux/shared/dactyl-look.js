export const LOOKS = ["dactyl", "dactyl-glass", "dactyl-frost"];

// a palette is a theme's solid name; glass and frost have their own form of some palettes
export const paletteOf = (theme) => theme.replace(/^dactyl-(glass|frost)(?=-|$)/, "dactyl");

export function formOf(palette, look, themes) {
  if (look === "dactyl") return palette;
  const name = palette.replace(/^dactyl(?=-|$)/, look);
  return name !== palette && themes.some((t) => t.name === name) ? name : null;
}

export const seeThrough = (colors) => /^#[0-9a-f]{6}(?!ff)[0-9a-f]{2}$/i.test(colors?.background ?? "");

// glass with an opaque theme, or plain with a translucent one
export const mismatched = (layout, colors) => LOOKS.includes(layout) && (layout !== "dactyl") !== seeThrough(colors);

const plain = (half) => (half === "light" ? "dactyl-light" : "dactyl");

// the layout and both themes to end up with. now: { layout, themes, back, half (the one on screen) }
// want: { pick: theme } from a list, { look: layout } from a toggle, or {} to put a mismatch right.
// back keeps the palettes that glass had to stand in Dactyl's theme for
export function planLook(now, want, themes) {
  const pal = {};
  for (const h of ["light", "dark"]) pal[h] = paletteOf(now.themes[h] ?? plain(h));
  const back = { ...now.back };
  let lead = now.half;
  let look = want.look ?? now.layout;
  if (want.pick) {
    lead = themes.find((t) => t.name === want.pick)?.light ? "light" : "dark";
    pal[lead] = paletteOf(want.pick);
    delete back[lead];
  }
  if (!want.look && look !== "dactyl" && !formOf(pal[lead], look, themes)) look = "dactyl";
  const out = { layout: look, themes: {}, back: look === "dactyl" ? {} : back };
  for (const h of ["light", "dark"]) {
    if (look === "dactyl") {
      out.themes[h] = back[h] && pal[h] === plain(h) ? back[h] : pal[h];
      continue;
    }
    const form = formOf(pal[h], look, themes);
    if (!form) out.back[h] = pal[h];
    out.themes[h] = form ?? formOf(plain(h), look, themes);
  }
  return out;
}

const HEX = /^#[0-9a-f]{6}([0-9a-f]{2})?$/i;
const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

// how far a fill stands out from what it is painted on, as the largest step of any channel
export function standsOut(fill, on) {
  if (!HEX.test(fill ?? "") || !HEX.test(on ?? "")) return 255;
  const alpha = fill.length === 9 ? parseInt(fill.slice(7), 16) / 255 : 1;
  const under = channels(on);
  return Math.round(Math.max(...channels(fill).map((c, i) => Math.abs(c - under[i]) * alpha)));
}

// for rows in a popup: several themes give hover, selected or raised (nearly) the popup's own color.
// only those are swapped for a wash of the text color; current is the fill of a selected raised row
export function onPopover(t) {
  const on = t.popover ?? t.chrome;
  const wash = (alpha) => (HEX.test(t.foreground ?? "") ? t.foreground.slice(0, 7) + alpha : t.selected);
  const hover = standsOut(t.hover, on) < 8 ? wash("0C") : t.hover;
  const selected = standsOut(t.selected, on) < 12 ? wash("17") : t.selected;
  return { ...t, hover, selected, current: standsOut(t.raised, on) < 12 ? selected : t.raised };
}

// the ground, edge and corners of every popup, dialog and menu
export const popupCard = (t, el) => el.rounded(12).bg(t.popover ?? t.chrome).border(1).border_color(t.border);
