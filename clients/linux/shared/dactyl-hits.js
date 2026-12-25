import { div } from "gpui-kit";
import { h_flex } from "gpui-base";

export function titleWithHits(t, text, hits, selected) {
  const base = selected ? (t.accent_foreground ?? "#FFFFFF") : t.foreground;
  if (!hits?.length) return div().text_color(base).child(text);
  const lit = new Set(hits);
  const parts = [];
  let cur = "";
  let on = false;
  [...text].forEach((ch, i) => {
    const h = lit.has(i);
    if (h !== on && cur) { parts.push([cur, on]); cur = ""; }
    on = h;
    cur += ch;
  });
  if (cur) parts.push([cur, on]);
  return h_flex().children(parts.map(([s, h]) =>
    div().text_color(h && !selected ? t.accent : base).when(h, (d) => d.font_semibold()).child(s.replace(/ /g, "\u00a0"))));
}
