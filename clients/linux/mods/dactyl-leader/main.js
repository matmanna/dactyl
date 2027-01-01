import { View, div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, shared, setShared, appHome, readTextFile, commands, notify, checking } from "herdr";
import { parse, Leader, eventToken, toRun, normalizeChord, pluginModes } from "./sequences.js";
import { loadList } from "./dactyl-rexkeys.js";
import { askClose, isClose } from "./dactyl-close.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { bindTabs, onTab, tabKey } from "./dactyl-tabs.js";

const FRESH = 15000;

export default class DactylLeader extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    this.leader = null;
    this.bare = false;
    if (checking()) return;
    const start = shared("dactyl.leader.start");
    const fresh = start && Date.now() - (start.at ?? 0) < FRESH ? start : {};
    const prefix = normalizeChord(fresh.prefix);
    setShared("dactyl.leader.start", null);
    setShared("dactyl.leader.open", props()?.overlay);
    cx.spawn(async (cx) => {
      let file = null;
      try {
        const text = await readTextFile(`${appHome()}/dactyl/sequences.json`);
        file = text ? JSON.parse(text) : null;
      } catch (e) {
        notify({ title: "Key sequences", body: `sequences.json: ${String(e?.message ?? e)}`, level: "error" });
        return this.close();
      }
      const parsed = parse(file);
      if (parsed.errors.length) notify({ title: "Key sequences", body: parsed.errors[0], level: "warning", timeout: 6000 });
      for (const [name, map] of pluginModes(await loadList())) if (!parsed.modes.has(name)) parsed.modes.set(name, map);
      this.bare = !parsed.tree.next?.size && !parsed.modes.size;
      this.leader = new Leader(parsed, prefix, fresh);
      this.handle.focus();
      cx.notify();
    });
  }

  close() {
    if (shared("dactyl.leader.open") === props()?.overlay) setShared("dactyl.leader.open", null);
    closeOverlay(props()?.overlay);
  }

  render() {
    const t = theme();
    const l = this.leader;
    const hint = !l ? "" : this.bare ? "No sequences bound" : l.options().slice(0, 8).join("  ");
    const key = (e, cx) => {
      cx.stop_propagation();
      if (!l || this.bare) return this.close();
      const token = eventToken(e);
      if (["shift", "control", "alt", "meta", "super"].includes(e.key)) return;
      const r = l.feed(token);
      if (r.pass) run("terminal.send_key", { keys: r.pass });
      if (r.run) {
        const call = toRun(r.run, commands());
        if (call && isClose(call[0])) askClose(call[0], call[1]);
        else if (call) run(call[0], call[1]);
      }
      if (r.done) this.close();
      else cx.notify();
    };
    return onTab(this.appear.on(h_flex().id("dactyl-leader")), (by, cx) => key(tabKey(by), cx)).w(320).h(34).px(12).gap(10).items_center().rounded(10)
      .bg(t.popover).border(1).border_color(t.border).text_size(13)
      .track_focus(this.handle)
      .on_key_down(key)
      .child(div().flex_none().font_medium().text_color(t.foreground).child(l?.label() || "Keys"))
      .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(hint));
  }
}
