// minimize, maximize and close, on the side and in the order GNOME and KDE are set to
import { div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { window, layout, shared, setShared, exec, run, checking } from "herdr";
import { onWindows } from "./dactyl-host.js";
import { behind, repeat } from "./dactyl-repeat.js";
import { askClose } from "./dactyl-close.js";
import { tip } from "./dactyl-shortcut.js";

const KEY = "dactyl.window.buttons";
const USUAL = { left: [], right: ["minimize", "maximize", "close"] };
const KDE = { I: "minimize", A: "maximize", X: "close" };

// other desktops keep the usual ones: GNOME's default, close alone, is in gsettings there too. Budgie calls itself Budgie:GNOME
const ASK = `case ":$XDG_CURRENT_DESKTOP:" in
*:Budgie:*) ;;
*:KDE:*) read=$(command -v kreadconfig6 || command -v kreadconfig5) || exit 0
  for side in "Left MS" "Right HIAX"; do timeout 2 "$read" --file kwinrc --group org.kde.kdecoration2 --key "ButtonsOn\${side% *}" --default "\${side#* }" || exit; done ;;
*:GNOME:*) timeout 2 gsettings get org.gnome.desktop.wm.preferences button-layout ;;
esac`;

// GNOME says 'appmenu:minimize,close', KDE a line of letters for each side
export function parseButtons(said) {
  const text = String(said ?? "").trim();
  const gnome = /^'(.*)'$/.exec(text)?.[1];
  if (gnome !== undefined) {
    const [left, right = ""] = gnome.split(":").map((s) => s.split(",").filter((b) => USUAL.right.includes(b)));
    return { left, right: right || [] };
  }
  const lines = String(said ?? "").replace(/\n$/, "").split("\n");
  if (lines.length !== 2) return null;
  const [left, right] = lines.map((s) => [...s].map((c) => KDE[c]).filter(Boolean));
  return { left, right };
}

export function watchButtons(cx) {
  if (checking() || onWindows() || window()?.platform === "macos") return;
  repeat(cx, 15000, async () => {
    let said;
    try { said = await exec("sh", ["-c", ASK], { timeout: 5000 }); } catch { return; }
    if (said.code !== 0) return;
    const next = parseButtons(said.stdout);
    if (JSON.stringify(next) !== JSON.stringify(shared(KEY) ?? null)) setShared(KEY, next);
  }, behind);
}

export const glass = () => /^dactyl-(glass|frost)/.test(layout()?.theme?.dark ?? "");
// glass layouts: a raised pill. plain layouts: a bare glyph on a soft square, filled only on hover
export const pill = (el, t) => glass() ? el.bg(t.raised).border(1).border_color(t.border).rounded_full() : el.rounded(7);

const icon = (name) => (name === "minimize" ? "minus" : name === "close" ? "x" : window()?.maximized ? "restore" : "square");

const title = (name) => (name === "minimize" ? "Minimize" : name === "close" ? tip("Close", "window.close") : window()?.maximized ? "Restore" : "Maximize");

export const buttonsAt = (side) => (!window()?.buttons || window()?.platform === "macos" ? [] : (shared(KEY) ?? USUAL)[side] ?? []);

// null when there are none to draw on this side
export function windowButtons(t, side) {
  const names = buttonsAt(side);
  if (!names.length) return null;
  return h_flex().id(`tb-win-${side}`).gap(4).items_center().children(names.map((name) =>
    pill(div().id(`tb-${name}`).size(26).flex_none().flex().items_center().justify_center(), t)
      .text_color(t.muted)
      .hover((s) => s.bg(name === "close" ? t.failed : t.hover).text_color(t.foreground))
      .active((s) => s.opacity(0.8))
      .tooltip(title(name))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click(() => (name === "close" ? askClose("window.close") : run(`window.${name}`)))
      .child(svg(`mods/dactyl-topbar/${icon(name)}.svg`).size(14))));
}
