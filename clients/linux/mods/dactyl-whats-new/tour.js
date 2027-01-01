// the larger view: one highlight at a time with its clip, then the smaller changes and earlier versions as text
import { div, image, svg } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle } from "gpui-base";
import { props, closeOverlay, theme, checking, settings } from "herdr";
import { Appear, reduced } from "./dactyl-motion.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { bindTabs, onTab, tabKey } from "./dactyl-tabs.js";
import { Elastic } from "./dactyl-scroll.js";
import { versions, notesOf, markSeen, settingPath } from "./dactyl-news.js";
import { openSettings } from "./dactyl-open-settings.js";

const RELEASES = "https://github.com/matmanna/dactyl/releases";
const RAIL = 220;
const NARROW = 640;
const PLAYS = 2;
// sizes come in window px
const unzoomed = (px) => px / (Number(settings()?.zoom) || 1);

export function pagesOf(notes) {
  const [now, ...older] = notes;
  if (!now) return [];
  return [
    ...now.highlights.map((h) => ({ kind: "highlight", label: h.title, ...h })),
    ...(now.also.length ? [{ kind: "list", label: "Also in this release", title: "Also in this release", lines: now.also }] : []),
    ...older.map((n) => ({
      kind: "list", older: true, label: n.version, title: n.version,
      lines: [...n.highlights.map(({ title, text, setting }) => ({ title, text, setting })), ...n.also],
    })),
  ];
}

// what the S key opens: a page with several links leaves them to the mouse
export function settingOn(page) {
  const all = [page?.setting, ...(page?.lines ?? []).map((l) => l.setting)].filter(Boolean);
  return all.length === 1 ? all[0] : null;
}

export class Tour {
  constructor(cx) {
    this.appear = new Appear(cx);
    this.elastic = new Elastic(ScrollHandle.new());
    this.pages = null;
    this.at = 0;
    this.turn = 0;
    this.playing = false;
    this.narrow = false;
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    cx.spawn(async (cx) => {
      const notes = (await Promise.all((await versions()).map((v) => notesOf(v).catch(() => null)))).filter(Boolean);
      this.version = notes[0]?.version;
      this.pages = pagesOf(notes);
      // what Enter walks through; earlier versions are there to be picked
      this.last = this.pages.filter((p) => !p.older).length - 1;
      markSeen(this.version);
      this.go(cx, 0);
    });
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  go(cx, to) {
    if (!this.pages?.length) return cx.notify();
    this.at = Math.max(0, Math.min(this.pages.length - 1, to));
    this.turn++;
    this.playing = false;
    if (!reduced()) this.play(cx);
    cx.notify();
  }

  // a clip redraws the window for as long as it shows, so it rests on its last picture after a while
  play(cx) {
    const page = this.pages[this.at];
    if (!page?.clip || checking()) return;
    this.playing = true;
    const turn = ++this.turn;
    if (page.still && page.seconds) cx.timer.after(page.seconds * 1000 * PLAYS, (cx) => {
      if (turn !== this.turn) return;
      this.playing = false;
      cx.notify();
    });
    cx.notify();
  }

  openSetting(setting) {
    this.close();
    openSettings(setting.section, undefined, { row: setting.row, find: setting.find });
  }

  next(cx) {
    if (!this.pages?.length || this.at >= this.last) return this.close();
    this.go(cx, this.at + 1);
  }

  key(e, cx) {
    const back = e.key === "up" || e.key === "left" || e.key === "k" || (e.key === "tab" && e.modifiers?.shift);
    if (e.key === "escape") this.close();
    else if (e.key === "enter") this.next(cx);
    else if (back) this.go(cx, this.at - 1);
    else if (["down", "right", "tab", "j"].includes(e.key)) this.go(cx, this.at + 1);
    else if (e.key === "space") { if (!this.playing) this.play(cx); }
    else if (e.key === "s" && !e.modifiers?.control && settingOn(this.pages?.[this.at])) this.openSetting(settingOn(this.pages[this.at]));
    else return;
    cx.stop_propagation();
  }

  row(t, page, i) {
    const on = i === this.at;
    return div().id(`wn-row-${i}`).px(10).py(7).rounded(8).flex_none().text_size(13).line_height("18px")
      .text_color(on ? t.foreground : t.muted).when(on, (e) => e.bg(t.selected).font_medium())
      .hover((s) => s.bg(on ? t.selected : t.hover).text_color(t.foreground))
      .on_click((_e, cx) => this.go(cx, i)).child(page.label);
  }

  rail(t) {
    const rows = this.pages.map((p, i) => [p, this.row(t, p, i)]);
    const older = rows.filter(([p]) => p.older).map(([, el]) => el);
    return v_flex().id("wn-rail").w(RAIL).h_full().flex_none().p(12).gap(2).border_r(1).border_color(t.border)
      .child(v_flex().px(10).pt(6).pb(12).gap(2).flex_none()
        .child(div().text_size(15).font_medium().text_color(t.foreground).child("What's new"))
        .child(div().text_size(12).text_color(t.muted).child(this.version)))
      .child(scrollbar("wn-rows", v_flex().id("wn-rows").flex_1().min_h(0).gap(2).overflow_y_scroll()
        .children(rows.filter(([p]) => !p.older).map(([, el]) => el))
        .when(older.length > 0, (e) => e.child(div().px(10).pt(14).pb(4).flex_none().text_size(12).text_color(t.dim).child("Earlier versions")).children(older)), true))
      .child(div().id("wn-all").px(10).py(6).flex_none().rounded(8).cursor_pointer().text_size(12).text_color(t.muted)
        .hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => cx.open_url(RELEASES)).child("All releases"));
  }

  picture(t, page) {
    const file = this.playing ? page.clip : page.still ?? page.clip;
    if (!file) return null;
    const width = this.width ?? 610;
    return div().id("wn-picture").relative().w_full().h(Math.round(width * 9 / 16)).flex_none().rounded(8).overflow_hidden().border(1).border_color(t.border)
      .on_size_change((size, cx) => {
        const width = unzoomed(size.width);
        if (width === this.width) return;
        this.width = width;
        cx.notify();
      })
      .child(div().absolute().inset_0().when(Boolean(page.still), (e) => e.child(image(page.still).size_full().rounded(7))))
      .when(this.playing, (e) => e.child(div().absolute().inset_0().child(image(page.clip).size_full().rounded(7))))
      .when(!this.playing && Boolean(page.clip), (e) => e.child(div().id("wn-play").absolute().right(10).bottom(10).size(28).flex().items_center().justify_center()
        .rounded(8).bg(t.popover).border(1).border_color(t.border).text_color(t.muted).hover((s) => s.text_color(t.foreground))
        .tooltip("Play").on_click((_e, cx) => this.play(cx)).child(svg("mods/dactyl-whats-new/play.svg").size(14))));
  }

  // the setting that turns a change off or sets it up
  link(t, id, setting, key = "") {
    return h_flex().w_full().child(h_flex().id(id).flex_none().max_w_full().gap(8).items_center().text_size(12).line_height("20px").text_color(t.muted)
      .hover((s) => s.text_color(t.foreground)).on_click(() => this.openSetting(setting))
      .child(div().min_w(0).underline().child(settingPath(setting))).when(Boolean(key), (e) => e.child(div().text_size(11).text_color(t.dim).child(key))));
  }

  page(t, page) {
    const words = (el, text) => el.text_size(13).line_height("20px").text_color(t.muted).child(text);
    if (page.kind === "highlight") {
      const picture = this.picture(t, page);
      return v_flex().id(`wn-page-${this.at}`).w_full().gap(16).children(picture ? [picture] : [])
        .child(v_flex().w_full().gap(4)
          .child(div().text_size(17).font_semibold().text_color(t.foreground).child(page.title))
          .child(words(div().w_full(), page.text))
          .when(Boolean(page.setting), (e) => e.child(this.link(t, "wn-setting", page.setting, "S").pt(4))));
    }
    return v_flex().id(`wn-page-${this.at}`).w_full().gap(14)
      .child(div().text_size(17).font_semibold().text_color(t.foreground).child(page.title))
      .children(page.lines.map((l, i) => v_flex().w_full().gap(2)
        .when(Boolean(l.title), (e) => e.child(div().text_size(13).font_medium().text_color(t.foreground).child(l.title)))
        .child(words(div().w_full(), l.text))
        .when(Boolean(l.setting), (e) => e.child(this.link(t, `wn-setting-${i}`, l.setting, settingOn(page) ? "S" : "")))));
  }

  render() {
    const t = onPopover(theme());
    const page = this.pages?.[this.at];
    const done = this.at >= (this.last ?? 0);
    const empty = this.pages && !page;
    const body = v_flex().flex_1().min_w(0).h_full()
      .child(scrollbar(`wn-body-${this.at}`, this.elastic.attach(div().id(`wn-body-${this.at}`).flex_1().min_h(0).w_full().overflow_y_scroll().px(24))
        .children(this.elastic.rows(page ? [div().w_full().flex_none().pt(24).pb(8).child(this.page(t, page))] : empty ? [div().pt(24).text_size(13).text_color(t.muted).child("No release notes in this copy")] : [])), true))
      .child(h_flex().flex_none().px(16).py(12).gap(4).justify_end()
        .when(!done, (e) => e.child(dialogButton(t, "wn-close", "Close", { key: "Esc" }).on_click(() => this.close())))
        .when(Boolean(page), (e) => e.child(dialogButton(t, "wn-next", done ? "Done" : "Next", { key: "Enter", strong: true }).on_click((_e, cx) => this.next(cx)))));
    const card = this.appear.on(h_flex().id("wn-card")).w(880).h(540).max_w_full().max_h_full().bg(t.popover).rounded(12).border(1).border_color(t.border).overflow_hidden()
      .on_mouse_down_out(() => this.close())
      .on_size_change((size, cx) => {
        const narrow = unzoomed(size.width) < NARROW;
        if (narrow !== this.narrow) { this.narrow = narrow; cx.notify(); }
      })
      .children(page && !this.narrow ? [this.rail(t), body] : [body]);
    return onTab(div().id("dactyl-whats-new"), (by, cx) => this.key(tabKey(by), cx)).size_full().flex().items_center().justify_center().p(16).track_focus(this.handle)
      .on_key_down((e, cx) => this.key(e, cx))
      .child(card);
  }
}
