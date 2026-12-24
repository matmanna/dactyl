import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { run, props, closeOverlay, theme, themes, layout, spaces, appHome, readTextFile, writeTextFile, setShared } from "herdr";
import { themeGroup, themeTitle } from "./dactyl-themes.js";

const FILE = () => `${appHome()}/dactyl/groups.json`;

async function editGroups(change) {
  const before = await readTextFile(FILE());
  let g = { list: [], of: {} };
  try {
    const parsed = JSON.parse(before ?? "null");
    if (parsed && Array.isArray(parsed.list)) g = { ...parsed, of: parsed.of ?? {} };
  } catch {}
  change(g);
  await writeTextFile(FILE(), JSON.stringify(g, null, 2) + "\n", before);
  setShared("dactyl.groups.rev", Date.now());
}

// app.theme stores the theme for its half; appearance decides which half shows
async function setAppearance(value) {
  const path = `${appHome()}/settings.json`;
  const before = await readTextFile(path);
  let s = {};
  try { s = JSON.parse(before ?? "{}") ?? {}; } catch { return; }
  if (value) s.appearance = value;
  else delete s.appearance;
  await writeTextFile(path, JSON.stringify(s, null, 2) + "\n", before);
}

const newId = () => "g" + Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36);

export default class DactylMenu extends View {
  init(_props, cx) {
    this.at = 0;
    this.mode = "menu";
    this.groups = [];
    this.of = {};
    this.handle = cx.focus_handle();
    this.handle.focus();
    cx.spawn(async (cx) => {
      try {
        const g = JSON.parse((await readTextFile(FILE())) ?? "null");
        if (g && Array.isArray(g.list)) { this.groups = g.list; this.of = g.of ?? {}; }
      } catch {}
      cx.notify();
    });
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  ask(mode, value, done) {
    this.mode = mode;
    this.done = done;
    this.text = value;
    this.input = InputState.new({ value });
    if (value) this.input.set_selected_range({ start: 0, end: value.length });
    this.input.on("change", () => { this.text = this.input.value(); });
    this.input.on("submit", () => this.finish());
    this.input.focus();
  }

  finish() {
    const name = (this.text ?? "").trim();
    const done = this.done;
    this.close();
    if (name) editGroups((g) => done(g, name));
  }

  items() {
    const p = props() ?? {};
    const id = p.target?.id;
    if (p.kind === "tab") {
      return [
        { label: "Rename tab", go: () => run("tab.rename", { id }) },
        { label: "New tab", go: () => run("tab.new", { space: p.target.space }) },
        { label: "Close tab", sep: true, go: () => run("tab.close", { id }) },
      ];
    }
    if (p.kind === "theme") {
      const now = theme();
      const same = (c) => c.chrome === now.chrome && c.background === now.background && c.foreground === now.foreground && c.accent === now.accent;
      const label = (n) => n.replace(/^dactyl-?/, "Dactyl ").trim().replace(/(^|[ -])([a-z])/g, (_m, a, b) => (a === "-" ? " " : a) + b.toUpperCase());
      // a glass layout only works with its own translucent themes, and they only work with it
      const look = /^dactyl-(glass|frost)/.exec(layout()?.theme?.dark ?? "")?.[0] ?? null;
      const fits = (n) => look ? n.startsWith(look) : n.startsWith("dactyl") && !/^dactyl-(glass|frost)/.test(n);
      const fitting = themes().filter((x) => fits(x.name));
      // the menu stays short: of the other themes it shows the one in use, and the palette searches the rest
      const more = fitting.filter((x) => themeGroup(x.name));
      const entry = (x, name) => ({
        label: name, note: x.light ? "Light" : "Dark", on: same(x.colors),
        go: () => { run("app.theme", { name: x.name }); setAppearance(x.light ? "light" : "dark"); },
      });
      const out = fitting.filter((x) => !themeGroup(x.name)).map((x) => entry(x, label(x.name)))
        .concat(more.filter((x) => same(x.colors)).slice(0, 1).map((x) => entry(x, themeTitle(x.name))));
      if (more.length) {
        out.push({ label: "More themes...", note: String(more.length), sep: true, go: () => {
          setShared("dactyl.palette.start", { query: ":", group: themeGroup(more[0].name), at: Date.now() });
          run("mod.open", { name: "dactyl-palette" });
        } });
      }
      return out.concat([{ label: "Match system", sep: !more.length, go: () => setAppearance(null) }]);
    }
    if (p.kind === "group") {
      const group = this.groups.find((g) => g.id === id);
      return [
        { label: "Rename group", keep: true, go: () => this.ask("name", group?.name ?? "", (g, name) => {
          const it = g.list.find((x) => x.id === id);
          if (it) it.name = name;
        }) },
        { label: "Delete group", sep: true, keep: true, go: () => { this.mode = "delete"; } },
      ];
    }
    const space = spaces().find((s) => s.id === id);
    const local = space && !space.machine;
    const current = this.of[id];
    const out = [
      { label: "Rename session", go: () => run("space.rename", { id }) },
      { label: "New tab", go: () => run("tab.new", { space: id }) },
    ];
    if (local) {
      this.groups.filter((g) => g.id !== current).forEach((g, i) => out.push({
        label: `Move to ${g.name}`, sep: i === 0, go: () => editGroups((d) => { d.of[id] = g.id; }),
      }));
      out.push({ label: "Move to new group", sep: this.groups.length === (current ? 1 : 0), keep: true, go: () => this.ask("name", "", (g, name) => {
        const gid = newId();
        g.list.push({ id: gid, name, color: null, folded: false });
        g.of[id] = gid;
      }) });
      if (current) out.push({ label: "Remove from group", go: () => editGroups((d) => { delete d.of[id]; }) });
    }
    out.push({ label: "Close session", sep: true, go: () => run("space.close", { id }) });
    return out;
  }

  choose(i, cx) {
    const it = this.items()[i];
    if (!it) return;
    if (!it.keep) this.close();
    it.go();
    cx.notify();
  }

  render(cx) {
    const t = theme();
    const box = v_flex().id("dactyl-menu").track_focus(this.handle).w_full().min_h(0).p(5).bg(t.popover).text_size(12.8);
    const button = (id, label, action, strong) =>
      div().id(id).h(28).px(12).flex().items_center().rounded(7).cursor_pointer()
        .text_color(strong ? t.foreground : t.muted).when(strong, (e) => e.bg(t.selected))
        .hover((s) => s.bg(t.hover)).on_click(action).child(label);
    if (this.mode === "name") {
      return box.p(10).gap(10)
        .on_key_down((e) => { if (e.key === "escape") this.close(); })
        .child(div().text_color(t.muted).child("Group name"))
        .child(Input.new(this.input))
        .child(h_flex().gap(6).justify_end()
          .child(button("dm-cancel", "Cancel", () => this.close(), false))
          .child(button("dm-save", "Save", () => this.finish(), true)));
    }
    if (this.mode === "delete") {
      const id = props()?.target?.id;
      const group = this.groups.find((g) => g.id === id);
      const remove = () => {
        this.close();
        editGroups((g) => {
          g.list = g.list.filter((x) => x.id !== id);
          for (const k of Object.keys(g.of)) if (g.of[k] === id) delete g.of[k];
        });
      };
      return box.p(10).gap(8)
        .on_key_down((e) => { if (e.key === "escape") this.close(); else if (e.key === "enter") remove(); })
        .child(div().text_color(t.foreground).child(`Delete ${group?.name ?? "group"}?`))
        .child(div().text_size(12).text_color(t.muted).child("Its sessions stay open and move out of the group."))
        .child(h_flex().gap(6).justify_end()
          .child(button("dm-cancel", "Cancel", () => this.close(), false))
          .child(button("dm-delete", "Delete", remove, true)));
    }
    const list = this.items();
    return box
      .on_key_down((e, cx) => {
        if (e.key === "down") this.at = (this.at + 1) % list.length;
        else if (e.key === "up") this.at = (this.at + list.length - 1) % list.length;
        else if (e.key === "enter") this.choose(this.at, cx);
        else if (e.key === "escape") this.close();
        else return;
        cx.notify();
      })
      .children(list.map((it, i) =>
        v_flex()
          .when(Boolean(it.sep) && i > 0, (el) => el.child(div().mx(7).my(4).h(1).bg(t.border)))
          .child(h_flex().id(`dm-${i}`).h(31).px(10).rounded(7).items_center().text_color(t.foreground).cursor_pointer()
            .when(i === this.at, (el) => el.bg(t.selected))
            .hover((s) => s.bg(t.hover))
            .on_click((_e, cx) => this.choose(i, cx))
            .child(div().flex_1().min_w(0).truncate().when(Boolean(it.on), (e) => e.font_medium()).child(it.label))
            .when(Boolean(it.note), (el) => el.child(div().flex_none().text_size(11).text_color(it.on ? t.foreground : t.dim).child(it.on ? `${it.note}, current` : it.note))))
      ));
  }
}
