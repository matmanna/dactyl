import { View, div } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle } from "gpui-base";
import { run, props, openOverlay, closeOverlay, theme, themes, layout, spaces, panes, terminals, appHome, readTextFile, setShared, notify } from "herdr";
import { newField, field } from "./dactyl-field.js";
import { editJson } from "./dactyl-save.js";
import { editGroups, groupsFile, regroup } from "./dactyl-groups.js";
import { editProjects, mark } from "./dactyl-projects.js";
import { askClose } from "./dactyl-close.js";
import { shortcut } from "./dactyl-shortcut.js";
import { rex, serverIdOf } from "./dactyl-rexhost.js";
import { tabLabel } from "./dactyl-icons.js";
import { themeGroup, themeLabel, themeTitle } from "./dactyl-themes.js";
import { paletteOf } from "./dactyl-look.js";
import { wear, shownTheme } from "./dactyl-wear.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { FromPointer, menuMove } from "./dactyl-menus.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { Stops, bindTabs, onTab } from "./dactyl-tabs.js";
import { blocks, problem, loadBlocks, openBlock, askOptions, openProblem } from "./dactyl-blockopen.js";
import { isBrowser } from "./dactyl-bar.js";
import { blockRows, keyIsHere } from "./dactyl-blocks.js";
import { openSettings } from "./dactyl-open-settings.js";
import { whyNotServer, whyNotTab } from "./dactyl-pull.js";
import { takers } from "./dactyl-into.js";
import { barHidden, showBar } from "./dactyl-reveal.js";
import { aboveBar } from "./dactyl-status.js";
import { renameRefusal, deleteRefusal, worktreeAt, titleOf } from "./dactyl-worktrees.js";
import { openWorktrees, placeOf, worktreesOf, shownPlace, realFolder } from "./dactyl-worktree-work.js";
import { Held } from "./dactyl-held.js";
import { askRename } from "./dactyl-rename.js";
import { fitHeight } from "./dactyl-fit.js";
import { agentsMenu } from "./dactyl-agents-list.js";
import { scrollbar } from "./dactyl-scrollbar.js";

// how long a session's menu waits for git before it opens without what git would add
const PATIENCE = 400;
// how long and how wide the last click is held back from what is behind the menu
const AGAIN = 500;
const GUARD = 24;

// app.theme stores the theme for its half; appearance decides which half shows
function setAppearance(value) {
  return editJson(`${appHome()}/settings.json`, (data) => {
    const s = data ?? {};
    if (value) s.appearance = value;
    else delete s.appearance;
    return s;
  });
}

const newId = () => "g" + Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36);

const boxed = () => props()?.tab === "pane" && !props()?.kind;

export default class DactylMenu extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.spot = new FromPointer(props()?.keyboard);
    this.at = this.spot.first;
    this.mode = "menu";
    this.groups = [];
    this.of = {};
    this.keys = new Held();
    this.handle = cx.focus_handle();
    this.scroll = ScrollHandle.new();
    // the app draws its own box around a terminal's menu, which cannot open upwards
    if (boxed()) {
      cx.timer.after(0, () => {
        this.close();
        openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind: "pane", tab: "pane", target: props()?.target } });
      });
      return;
    }
    if (props()?.kind === "guard") { cx.timer.after(AGAIN, () => this.close()); return; }
    this.handle.focus();
    bindTabs(cx);
    if (props()?.kind === "space") this.findWorktrees(cx);
    else cx.spawn(async (cx) => { await this.readGroups(); cx.notify(); });
    if (props()?.tab === "pane" || ["tab", "open"].includes(props()?.kind)) cx.spawn(async (cx) => {
      if (await loadBlocks()) cx.notify();
    });
  }

  async readGroups() {
    try {
      const g = JSON.parse((await readTextFile(groupsFile())) ?? "null");
      if (g && Array.isArray(g.list)) { this.groups = g.list; this.of = g.of ?? {}; }
    } catch {}
  }

  // a session's menu opens once with all its rows, so that none moves under the pointer afterwards
  findWorktrees(cx) {
    const groups = this.readGroups();
    const space = spaces().find((s) => s.id === props()?.target?.id);
    if (!space) return cx.spawn(async (cx) => { await groups; cx.notify(); });
    const { cwd, branch } = placeOf(space);
    this.repository = branch ? { worktrees: [], mine: null } : null;
    this.holding = true;
    cx.spawn(async (cx) => {
      const [found] = await Promise.all([this.readWorktrees(space, cwd).catch(() => null), groups]);
      if (!this.holding) return cx.notify();
      if (found) this.repository = found;
      this.open(cx);
    });
    cx.timer.after(PATIENCE, (cx) => this.open(cx));
  }

  open(cx) {
    if (!this.holding) return;
    this.holding = false;
    this.appear = new Appear(cx, MENU);
    this.spot.turn();
    cx.notify();
  }

  async readWorktrees(space, cwd) {
    const shown = shownPlace();
    const near = shown.machine === (space.machine ?? null);
    const [found, at] = await Promise.all([worktreesOf(cwd, space.machine), near ? realFolder(shown.cwd, shown.machine) : null]);
    if (!found?.mine) return found;
    const here = near && worktreeAt(found.worktrees, at)?.path === found.mine.path;
    const tabs = new Set(space.tabs.map((t) => t.id));
    const used = new Set(panes().filter((p) => tabs.has(p.tab)).map((p) => worktreeAt(found.worktrees, p.cwd)?.path).filter(Boolean));
    return { ...found, here, several: used.size > 1 };
  }

  worktreeItems(id) {
    if (!this.repository) return [];
    const { worktrees, mine, here, several } = this.repository;
    const item = (label, command, verb) => ({ label, key: shortcut(`dactyl-topbar.${command}`), go: () => {
      openWorktrees(verb, id, this.chosenBy);
      if (!this.chosenBy) this.guard();
    } });
    const one = mine && !several;
    return [
      { ...item("New worktree", "worktree_new", "new"), sep: true },
      item("Open worktree...", "worktrees", ""),
      ...(one && !renameRefusal(mine, worktrees) ? [item(`Rename worktree ${titleOf(mine)}`, "worktree_rename", "rename")] : []),
      ...(one && !deleteRefusal(mine, worktrees, here) ? [item(`Delete worktree ${titleOf(mine)}`, "worktree_delete", "delete")] : []),
    ];
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  ask(mode, value, done, cx) {
    this.mode = mode;
    this.spot.turn();
    this.done = done;
    this.text = value;
    this.input = newField(cx, { value });
    if (value) this.input.set_selected_range({ start: 0, end: value.length });
    this.input.on("change", () => { this.text = this.input.value(); });
    this.input.on("submit", (_e, cx) => this.finish(cx));
    this.input.focus();
    this.stops = new Stops(cx, this.handle, this.input);
  }

  // closing the popup drops whatever it was still waiting on, so close after the write
  save(cx, work) {
    if (this.saving) return;
    this.saving = true;
    cx.spawn(async () => {
      try {
        await work();
      } catch (e) {
        notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
      }
      this.close();
    });
  }

  finish(cx) {
    const name = (this.text ?? "").trim();
    const done = this.done;
    if (!name) return this.close();
    this.save(cx, () => editGroups((g) => done(g, name)));
  }

  paneItems(target) {
    const all = terminals();
    const term = all.find((x) => x.address === target.terminal);
    const parent = term?.parent && all.find((x) => x.address === term.parent);
    const toProgram = term?.labels?.["herdr.right-click"] === "program";
    // a terminal outside a tab (a floating window) has no pane to split or close
    const inTab = panes().some((x) => x.pane === target.pane);
    const pane = target.pane;
    const item = (label, command, args) => ({ label, key: shortcut(command, args), go: () => run(command, args) });
    return [
      ...(inTab ? [
        item("Rename pane", "pane.rename", { pane }),
        item("Split right", "pane.split", { direction: "right", pane }),
        item("Split down", "pane.split", { direction: "down", pane }),
        item("Zoom pane", "pane.zoom", { pane }),
        ...(whyNotTab(pane) ? [] : [{ label: "Move pane to new tab", key: shortcut("dactyl-topbar.pane_to_tab"), go: () => run(`dactyl-topbar.pane_to_tab:${pane}`) }]),
        ...(takers({ pane }).length ? [{ label: "Move pane to session...", key: shortcut("dactyl-topbar.pane_to_session"), go: () => run(`dactyl-topbar.pane_to_session:${pane}`) }] : []),
      ] : []),
      ...(term ? [toProgram
        ? item("Use this right-click menu", "terminal.right_click", { terminal: term.address, to: "menu" })
        : item("Send right-clicks to program", "terminal.right_click", { terminal: term.address, to: "program" })] : []),
      ...(inTab && isBrowser(term) ? [{ label: "Toggle devtools", key: shortcut("dactyl-topbar.page_devtools"), go: () => run(`dactyl-topbar.page_devtools:${pane}`) }] : []),
      ...(inTab ? this.blockItems({ pane }) : []),
      ...(parent ? [item(`Send back to ${parent.name || parent.address}`, "terminal.park", { terminal: term.address })] : []),
      ...(barHidden() ? [{ label: "Show the tab bar", sep: true, work: showBar }] : []),
      ...(inTab ? [{ label: "Close pane", sep: true, key: shortcut("pane.close"), go: () => askClose("pane.close", { pane }) }] : []),
    ];
  }

  blockItems(where, head) {
    return blockRows(blocks(), problem(), head).map((r) => ({
      label: r.label, head: r.head, note: r.note,
      ...(r.block ? { work: () => openBlock(r.block, where) } : { go: r.problem ? openProblem : () => {
        setShared("dactyl.palette.start", { query: ">", group: "Blocks", at: Date.now(), ...(where.place === "session" ? { where } : {}) });
        run("mod.open", { name: "dactyl-palette" });
      } }),
      options: r.block && !r.block.reason ? () => (r.block.settings?.length ? openSettings("blocks", r.block.flavor) : askOptions(r.block, where)) : null,
    }));
  }

  // the sidebar's new session button: blocks run on this computer, so elsewhere there is a terminal only
  sessionItems({ machine, rex: server }) {
    const away = machine || server;
    // without a machine the window uses the one in view
    const open = () => run("space.new", { machine: machine ?? "" });
    const terminal = { label: "Terminal", key: away || !keyIsHere(spaces()) ? null : shortcut("space.new"),
      ...(server ? { work: () => rex("new-session", server).catch(() => {}) } : { go: open }) };
    return away ? [terminal] : [terminal, ...this.blockItems({ place: "session" }, "Blocks")];
  }

  items() {
    const p = props() ?? {};
    const id = p.target?.id;
    // the app opens this as the terminal's right-click menu too, with { tab: "pane", target }
    if (p.tab === "pane") return this.paneItems(p.target ?? {});
    if (this.splitting) {
      return [["Left", "left"], ["Right", "right"], ["Above", "up"], ["Below", "down"]].map(([label, way]) => (
        { label, key: shortcut(`dactyl-topbar.tab_split_${way}`), go: () => run(`dactyl-topbar.tab_split_${way}:${id}`) }));
    }
    if (p.kind === "tab") {
      const space = spaces().find((s) => s.id === p.target.space);
      const tabs = space?.tabs ?? [];
      const tab = tabs.find((x) => x.id === id);
      const movable = tab && !tab.settled && tabs.filter((x) => !x.settled).length > 1;
      const move = (label, by) => ({ label, key: shortcut("tab.move", { by }), go: () => run("tab.move", { id, by }) });
      return [
        { label: "Rename tab", key: shortcut("tab.rename"), go: () => run("tab.rename", { id }) },
        { label: "New tab", key: shortcut("tab.new"), go: () => run("tab.new", { space: p.target.space }) },
        tab?.settled
          ? { label: "Bring tab back", go: () => run("tab.unsettle", { id }) }
          : { label: "Put tab away", go: () => run("tab.settle", { id }) },
        ...(movable ? [move("Move tab left", -1), move("Move tab right", 1)] : []),
        ...(movable && !whyNotServer(space, "split") ? [{ label: "Move tab into split...", keep: true, go: () => { this.splitting = true; this.at = 0; } }] : []),
        ...(takers({ tab: id }).length ? [{ label: "Move tab to session...", key: shortcut("dactyl-topbar.tab_to_session"), go: () => run(`dactyl-topbar.tab_to_session:${id}`) }] : []),
        ...this.blockItems({ space: p.target.space, place: "tab" }, "New tab with"),
        { label: "Close tab", sep: true, key: shortcut("tab.close"), go: () => askClose("tab.close", { id }) },
      ];
    }
    if (p.kind === "open") {
      if (p.target?.place === "session") return this.sessionItems(p.target);
      const { place = "right", pane, space } = p.target ?? {};
      const [command, args] = place === "tab" ? ["tab.new", space ? { space } : {}] : ["pane.split", { direction: place, pane }];
      return [
        { label: "Terminal", key: shortcut(command, args), go: () => run(command, args) },
        ...this.blockItems({ pane, space, place }, "Blocks"),
      ];
    }
    if (p.kind === "away") {
      const tabs = spaces().find((s) => s.id === id)?.tabs ?? [];
      return tabs.filter((x) => x.settled).map((x) => ({
        label: `Bring back ${tabLabel(x, panes().find((pn) => pn.tab === x.id))}`,
        go: () => { run("tab.unsettle", { id: x.id }); run("tab.select", { id: x.id }); },
      }));
    }
    if (p.kind === "theme") {
      const shown = paletteOf(shownTheme() ?? "");
      const same = (x) => x.name === shown;
      const fitting = themes().filter((x) => x.name.startsWith("dactyl") && paletteOf(x.name) === x.name);
      // the menu stays short: of the other themes it shows the one in use, and the palette searches the rest
      const more = fitting.filter((x) => themeGroup(x.name));
      const entry = (x, name) => ({
        label: name, note: x.light ? "Light" : "Dark", on: same(x),
        work: () => { wear({ pick: x.name }); return setAppearance(x.light ? "light" : "dark"); },
      });
      const out = fitting.filter((x) => !themeGroup(x.name)).map((x) => entry(x, themeLabel(x.name)))
        .concat(more.filter(same).slice(0, 1).map((x) => entry(x, themeTitle(x.name))));
      if (more.length) {
        out.push({ label: "More themes...", note: String(more.length), sep: true, go: () => {
          setShared("dactyl.palette.start", { query: ":", group: themeGroup(more[0].name), at: Date.now() });
          run("mod.open", { name: "dactyl-palette" });
        } });
      }
      return out.concat([{ label: "Match system", sep: !more.length, work: () => setAppearance(null) }]);
    }
    if (p.kind === "agents") return agentsMenu();
    if (p.kind === "group") {
      const group = this.groups.find((g) => g.id === id);
      return [
        { label: "Rename group", keep: true, go: (cx) => this.ask("name", group?.name ?? "", (g, name) => {
          const it = g.list.find((x) => x.id === id);
          if (it) it.name = name;
        }, cx) },
        { label: "Delete group", sep: true, keep: true, go: (cx) => { this.mode = "delete"; this.spot.turn(); this.handle.focus(); this.stops = new Stops(cx, this.handle); } },
      ];
    }
    const space = spaces().find((s) => s.id === id);
    const local = space && !space.machine && !serverIdOf(space);
    const target = props()?.target ?? {};
    // a worktree can show in a group it has only by following its repository
    const raw = target.group !== undefined ? target.group : this.of[id];
    const current = this.groups.some((g) => g.id === raw) ? raw : null;
    const out = [
      { label: "Rename session", key: shortcut("space.rename"), go: () => askRename(id) },
      { label: "New tab", key: shortcut("tab.new"), go: () => run("tab.new", { space: id }) },
    ];
    if (local) {
      this.groups.filter((g) => g.id !== current).forEach((g, i) => out.push({
        label: `Move to ${g.name}`, sep: i === 0, work: () => editGroups((d) => regroup(d, id, g.id)),
      }));
      out.push({ label: "Move to new group", sep: this.groups.length === (current ? 1 : 0), keep: true, go: (cx) => this.ask("name", "", (g, name) => {
        const gid = newId();
        g.list.push({ id: gid, name, color: null, folded: false });
        g.of[id] = gid;
      }, cx) });
      if (current) out.push({ label: "Remove from group", work: () => editGroups((d) => regroup(d, id, target.unfollow ?? null)) });
    }
    // the sidebar says whether this worktree sits in its project or was taken out
    const { project, out: leave } = target;
    if (local && project === "in") {
      out.push({ label: "Move out of project", work: async () => {
        await editProjects((p) => mark(p.apart, id, true));
        await editGroups((g) => regroup(g, id, leave?.group ?? null));
        for (const m of leave?.moves ?? []) run("space.move", m);
      } });
    } else if (local && project === "out") {
      out.push({ label: "Move back to project", work: async () => { await editProjects((p) => mark(p.apart, id, false)); await editGroups((g) => regroup(g, id, null)); } });
    }
    out.push(...this.worktreeItems(id));
    out.push({ label: "Close session", sep: true, key: shortcut("space.close"), go: () => askClose("space.close", { id }) });
    return out;
  }

  choose(i, cx, key = null) {
    this.chosenBy = key;
    const it = this.items()[i];
    if (!it || this.saving) return;
    if (it.work) return this.save(cx, it.work);
    if (!it.keep) this.close();
    it.go(cx);
    cx.notify();
  }

  // a second click would close the list, or reach what is behind the menu
  guard() {
    const at = globalThis.window?.mouse_position?.();
    if (at) openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: GUARD, height: GUARD, at: { x: at.x - GUARD / 2, y: at.y - GUARD / 2 }, props: { kind: "guard" } });
  }

  options(it) {
    this.close();
    it.options();
  }

  render(cx) {
    if (boxed()) return div();
    if (this.holding) return div().id("dactyl-menu").track_focus(this.handle).on_key_down((e) => { if (e.key === "escape") this.close(); });
    if (props()?.kind === "guard") return div().id("dactyl-menu-guard").size(GUARD).occlude();
    const t = onPopover(theme());
    const box = this.appear.on(v_flex().id("dactyl-menu")).track_focus(this.handle).w_full().min_h(0).p(5).rounded(12).bg(t.popover).border(1).border_color(t.border).text_size(12.8);
    const button = (id, label, action, strong) => dialogButton(t, id, label, { key: strong ? "Enter" : "Esc", strong, ring: this.stops?.at === Number(strong) }).on_click((e, cx) => { if (!this.spot.still()) action(e, cx); });
    const place = (el) => this.spot.place(el, () => this.close());
    if (this.mode === "name") {
      return place(this.stops.on(box, [() => this.close(), (cx) => this.finish(cx)]).p(10).gap(10)
        .on_key_down((e, cx) => { if (!this.stops.key(e, cx) && e.key === "escape") this.close(); })
        .child(div().text_color(t.muted).child("Group name"))
        .child(h_flex().w_full().h(24).child(field(t, this.input)))
        .child(h_flex().gap(4).justify_end()
          .child(button("dm-cancel", "Cancel", () => this.close(), false))
          .child(button("dm-save", "Save", (_e, cx) => this.finish(cx), true))));
    }
    if (this.mode === "delete") {
      const id = props()?.target?.id;
      const group = this.groups.find((g) => g.id === id);
      const remove = (cx) => {
        this.save(cx, () => editGroups((g) => {
          g.list = g.list.filter((x) => x.id !== id);
          for (const k of Object.keys(g.of)) if (g.of[k] === id) delete g.of[k];
        }));
      };
      return place(this.stops.on(box, [() => this.close(), remove]).p(10).gap(8)
        .track_focus(this.handle)
        .on_key_down((e, cx) => { if (this.stops.key(e, cx)) return; if (e.key === "escape") this.close(); else if (e.key === "enter") remove(cx); })
        .child(div().text_color(t.foreground).child(`Delete ${group?.name ?? "group"}?`))
        .child(div().text_size(12).text_color(t.muted).child("Its sessions stay open and move out of the group."))
        .child(h_flex().gap(4).justify_end()
          .child(button("dm-cancel", "Cancel", () => this.close(), false))
          .child(button("dm-delete", "Delete", (_e, cx) => remove(cx), true))));
    }
    const list = this.items();
    const on = t.accent_foreground ?? "#FFFFFF";
    const labels = list.map((it) => it.label);
    const menu = onTab(box, (by) => { this.scroll.scroll_to_item(this.at = menuMove({ key: by > 0 ? "down" : "up" }, labels, this.at) ?? this.at); })
      .on_key_up((e) => this.keys.up(e))
      .on_key_down((e, cx) => {
        const to = menuMove(e, labels, this.at);
        if (to !== null) this.scroll.scroll_to_item(this.at = to);
        else if (e.key === "enter") { if (!this.keys.repeats("enter", e.is_held)) this.choose(this.at, cx, "enter"); }
        else if (e.key === "right" && list[this.at]?.options) this.options(list[this.at]);
        else if (e.key === "escape") this.close();
        else return;
        cx.notify();
      })
      .child(scrollbar("dm-scroll", v_flex().id("dm-list").w_full().max_h(fitHeight(Infinity, 12)).overflow_y_scroll().track_scroll(this.scroll).children(list.map((it, i) =>
        v_flex()
          .flex_none()
          .when((Boolean(it.sep) || Boolean(it.head)) && i > 0, (el) => el.child(div().mx(7).my(4).h(1).bg(t.border)))
          .when(Boolean(it.head), (el) => el.child(div().px(10).py(2).text_size(11).text_color(t.dim).child(it.head)))
          .child(h_flex().id(`dm-${i}`).h(31).px(10).gap(8).rounded(7).items_center().text_color(i === this.at ? on : t.foreground)
            .when(i === this.at, (el) => el.bg(t.select ?? t.accent))
            .on_mouse_move((_e, cx) => { if (this.at !== i && !this.spot.still()) { this.at = i; cx.notify(); } })
            .on_click((_e, cx) => { if (!this.spot.still()) this.choose(i, cx); })
            .when(it.current !== undefined, (el) => el.child(div().size(6).rounded(3).flex_none().bg(it.current ? (i === this.at ? on : t.foreground) : "#00000000")))
            .child(div().flex_1().min_w(0).truncate().when(Boolean(it.on), (e) => e.font_medium()).child(it.label))
            .when(Boolean(it.note), (el) => el.child(div().flex_none().text_size(11).text_color(i === this.at ? on : it.on ? t.foreground : t.dim).child(it.on ? `${it.note}, current` : it.note)))
            .when(Boolean(it.key), (el) => el.child(div().flex_none().text_size(11).text_color(i === this.at ? on : t.dim).child(it.key)))
            .when(i === this.at && Boolean(it.options), (el) => el.child(
              div().id(`dm-options-${i}`).flex_none().px(8).py(2).rounded(6).text_size(11).text_color(on)
                .hover((h) => h.bg("#00000033")).on_click((ev, cx) => { cx.stop_propagation(); this.options(it); }).child("Options"))))
      ))));
    return props()?.kind === "away" ? aboveBar(menu) : place(menu);
  }
}
