import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { run, props, closeOverlay, theme, exec, hc, home, appHome, checking, readTextFile, writeTextFile } from "herdr";
import { placesOn, chosen, withCore, serverName } from "./core-setting.js";
import { tilde } from "./dactyl-bar.js";
import { onWindows, programName, kindOf } from "./dactyl-host.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";

const NAMES = { herdr: "herdr-core", dactyl: "dactyl-core" };
const ORDER = ["herdr", "dactyl"];

async function version(command) {
  try {
    const r = await exec(command, ["--version"], { timeout: 5000 });
    const text = r.stdout.trim();
    return r.code === 0 && text.startsWith("hc ") ? text.slice(3) : null;
  } catch {
    return null;
  }
}

export default class DactylCoreSwitch extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.at = 0;
    this.choice = null;
    this.opened = null;
    this.running = null;
    this.found = {};
    this.where = placesOn(onWindows(), appHome(), home());
    this.error = null;
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    cx.spawn(async (cx) => {
      if (!checking()) await this.probeLookup();
      await this.read();
      this.opened = this.choice?.id ?? null;
      this.at = Math.max(0, ORDER.indexOf(this.opened));
      cx.notify();
      if (checking()) return;
      await Promise.all([this.probeHerdr(), this.probeDactyl(), this.probeRunning()]);
      cx.notify();
    });
  }

  settingsPath() {
    return `${appHome()}/settings.json`;
  }

  // HERDR_CORE_DIRS replaces the app's search places, so no setting can mean either core
  async probeLookup() {
    if (onWindows()) return;
    try {
      const r = await exec("sh", ["-c", 'printf "%s\\n" "${HERDR_CORE_DIRS:-}"; command -v herdr-core || true'], { timeout: 5000 });
      const [dirs, herdr] = r.stdout.split("\n");
      if (herdr?.startsWith("/")) this.where.herdr = herdr;
      for (const dir of (dirs ?? "").split(":").filter(Boolean)) {
        for (const name of ["herdr-core", "hc"]) {
          if (!(await version(`${dir}/${name}`))) continue;
          let text = null;
          try { text = await readTextFile(`${dir}/${name}`); } catch {}
          this.where.unset = text?.includes("dactyl-core") ? "dactyl" : "herdr";
          return;
        }
      }
    } catch {}
  }

  async read() {
    const text = await readTextFile(this.settingsPath());
    try {
      this.choice = chosen(text, this.where);
      this.error = null;
    } catch {
      this.choice = null;
      this.error = "The settings file is not valid JSON, so the choice cannot be read or saved.";
    }
    return text;
  }

  async probeHerdr() {
    const v = await version(this.where.herdr);
    this.found.herdr = v ? { version: v } : { missing: `Not found on PATH or at ${tilde(this.where.herdr, home())}` };
  }

  async probeDactyl() {
    const shim = this.where.shim;
    if ((await kindOf(shim)) === null) {
      this.found.dactyl = { missing: `Not installed. Looked for its launcher at ${tilde(shim, home())}` };
      return;
    }
    const v = await version(shim);
    this.found.dactyl = v ? { version: v } : { missing: "Not installed. Looked for dactyl-core on PATH and at ~/.local/bin/dactyl-core" };
  }

  async probeRunning() {
    try {
      const status = JSON.parse((await hc(["server", "status", "--json"])).stdout);
      this.running = serverName(await programName(status.pid));
    } catch {
      this.running = null;
    }
  }

  usable(id) {
    return id === "herdr" ? this.where.unset === "herdr" || Boolean(this.found.herdr?.version) : Boolean(this.found.dactyl?.version);
  }

  choose(id, cx) {
    if (!this.usable(id) || this.error || this.choice?.id === id) return;
    cx.spawn(async (cx) => {
      for (let attempt = 0; attempt < 2; attempt++) {
        const before = await this.read();
        if (this.error) break;
        try {
          await writeTextFile(this.settingsPath(), withCore(before, id, this.where), before);
          await this.read();
          break;
        } catch {
          this.error = "The settings file could not be saved. Nothing was written.";
        }
      }
      cx.notify();
    });
  }

  pending() {
    const id = this.choice?.id;
    if (!id) return false;
    return this.running ? id !== this.running : id !== this.opened;
  }

  note(id) {
    const f = this.found[id];
    if (f?.missing) return f.missing;
    if (f?.version) return `Version ${f.version}`;
    return "";
  }

  state(id) {
    if (this.running === id) return "In use";
    if (this.choice?.id === id && this.pending()) return "After restart";
    return "";
  }

  footer() {
    if (this.error) return { text: this.error };
    const id = this.choice?.id;
    if (id === "other") return { text: `This app is set to a different core at ${tilde(this.choice.path, home())}. Choosing one here replaces that.` };
    if (id === "dactyl" && this.found.dactyl?.missing) return { text: "dactyl-core is chosen but not installed, so the app starts herdr-core." };
    if (!this.pending()) return null;
    const other = NAMES[id === "dactyl" ? "herdr" : "dactyl"];
    return { text: `${NAMES[id]} starts when the app restarts. Programs running now stay with ${other}.`, restart: true };
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  render(cx) {
    const t = onPopover(theme());
    const foot = this.footer();
    const row = (id, i) => {
      const on = this.choice?.id === id;
      const usable = this.usable(id);
      const state = this.state(id);
      return h_flex().id(`cs-${id}`).w_full().px(10).py(8).gap(10).items_center().rounded(8)
        .when(i === this.at, (e) => e.bg(t.selected))
        .when(usable, (e) => e.cursor_pointer().hover((s) => s.bg(t.hover)).on_click((_e, cx) => { this.at = i; this.choose(id, cx); }))
        .child(div().flex_none().size(14).rounded_full().border_1().border_color(on ? t.accent : t.input).flex().items_center().justify_center()
          .when(on, (e) => e.child(div().size(6).rounded_full().bg(t.accent))))
        .child(v_flex().flex_1().min_w(0).gap(2)
          .child(div().text_color(usable ? t.foreground : t.muted).when(on, (e) => e.font_medium()).child(NAMES[id]))
          .when(Boolean(this.note(id)), (e) => e.child(div().text_size(12).text_color(t.dim).child(this.note(id)))))
        .when(Boolean(state), (e) => e.child(div().flex_none().text_size(12).text_color(t.muted).child(state)));
    };
    const count = ORDER.length + (foot?.restart ? 1 : 0);
    const step = (by) => { this.at = (this.at + by + count) % count; };
    return onTab(this.appear.on(v_flex().id("dactyl-core-switch")), step).track_focus(this.handle).w_full().min_h(0).p(16).gap(12).rounded(12).bg(t.popover).border(1).border_color(t.border).text_size(13)
      .on_key_down((e, cx) => {
        if (e.key === "down") step(1);
        else if (e.key === "up") step(-1);
        else if (e.key === "enter" || e.key === "space") { if (ORDER[this.at]) this.choose(ORDER[this.at], cx); else if (foot?.restart) run("app.restart", {}); }
        else if (e.key === "escape") this.close();
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(h_flex().items_center()
        .child(div().flex_1().text_size(15).font_medium().text_color(t.foreground).child("Core"))
        .child(div().text_size(11).text_color(t.dim).child("Esc")))
      .child(div().text_color(t.muted).child("The core runs your terminals. Each core keeps its own sessions, and running programs do not move between cores."))
      .child(v_flex().gap(2).children(ORDER.map(row)))
      .when(Boolean(foot), (e) => e.child(h_flex().pt(12).gap(12).items_center().border_t_1().border_color(t.border)
        .child(div().flex_1().min_w(0).text_size(12).text_color(t.muted).child(foot.text))
        .when(Boolean(foot.restart), (b) => b.child(dialogButton(t, "cs-restart", "Restart", { strong: true, ring: this.at === ORDER.length }).on_click(() => run("app.restart", {}))))));
  }
}
