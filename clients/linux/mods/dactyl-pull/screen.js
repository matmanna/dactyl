// a terminal's rows as text. a view of its own, so the pointer's moves do not draw them again
import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme, settings } from "herdr";

// JetBrains Mono's cell for each px of its size
const CELL = { w: 0.6, h: 1.32 };
const SMALL = 0.56;

export default class Screen extends View {
  init(props) {
    this.rows = props.rows;
    this.small = props.small;
  }

  render() {
    const t = theme();
    const s = settings() ?? {};
    const by = this.small ? SMALL : 1;
    // herdr-app draws cells of whole pixels
    const zoom = Number(s.zoom) || 1;
    const whole = (by) => Math.round((Number(s.font_size) || 14) * by * zoom) / zoom;
    const size = whole(CELL.w) / CELL.w;
    const line = whole(CELL.h * (Number(s.terminal_line_height) || 1));
    const [padX, padY] = [s.terminal_padding ?? 6].flat();
    const own = { fg: t.foreground, bg: t.background };
    const color = (c) => own[c] ?? (typeof c === "number" ? t[`ansi${c}`] : c);
    return v_flex().size_full().overflow_hidden().px(this.small ? 12 : padX).pt(this.small ? 2 : padY ?? padX).font_family(s.font ?? "JetBrains Mono").text_size(size * by).text_color(t.foreground)
      .children(this.rows.map((row) => h_flex().h(line * by).flex_none().whitespace_nowrap().children(row.map(([said, fg, bg, bold]) => (
        div().flex_none().when(fg !== null, (e) => e.text_color(color(fg) ?? t.foreground)).when(bg !== null, (e) => e.bg(color(bg) ?? t.background))
          .when(bold, (e) => e.font_bold()).child(said.replace(/ /g, "\u00a0")))))));
  }
}
