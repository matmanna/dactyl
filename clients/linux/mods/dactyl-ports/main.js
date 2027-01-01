import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { spaces, panes, terminals, focused, theme, exec, hc, appHome, home, checking, readTextFile, closeOverlay, props, shared, setShared } from "herdr";
import { newField, field } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { workingDots, aboveBar } from "./dactyl-status.js";
import { serverOf, servers, loadServers, rexPorts } from "./dactyl-rexhost.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { Elastic } from "./dactyl-scroll.js";
import { LIST, STOP, TAKEN, CORE, parseListing, sessionPorts, hostFor, serverArgument, plainTarget, pickPort, parseForwards, toMachine, endsOf, stateLine, typedPort, takenPorts, lastLine } from "./ports.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { Stops, ringed } from "./dactyl-tabs.js";
import { onPopover } from "./dactyl-look.js";
import { openInBrowser } from "./dactyl-web.js";
import { onWindows } from "./dactyl-host.js";
import { openOutside } from "./dactyl-desktop.js";
import { dactyl, onCore, lastLine as said } from "./dactyl-command.js";
import { fitWidth, fitHeight } from "./dactyl-fit.js";

// forwards that this popup of an earlier version ran itself
const OLD = "dactyl.ports.forwards";
const WIDTH = 380;
// longer than the command waits for ssh
const PATIENCE = 60000;

const script = (text, args = [], options = {}) => exec("sh", ["-c", text, "sh", ...args.map(String)], options);

// the active session's terminals: the focused pane's first, then its tab's, then the rest
function session() {
  const space = spaces().find((s) => s.active) ?? null;
  const tabs = space?.tabs ?? [];
  const tabIds = new Set(tabs.map((t) => t.id));
  const activeTab = tabs.find((t) => t.active)?.id;
  const mine = panes().filter((p) => tabIds.has(p.tab) && p.terminal);
  const front = focused()?.terminal ?? mine.find((p) => p.focused)?.terminal ?? null;
  const rank = (p) => (p.terminal === front ? 0 : p.tab === activeTab ? 1 : 2);
  const list = [...mine].sort((a, b) => rank(a) - rank(b)).map((p) => p.terminal);
  const known = new Set(list);
  const all = terminals();
  for (let grew = true; grew;) {
    grew = false;
    for (const t of all) {
      if (known.has(t.address) || !known.has(t.parent) || (t.state && t.state !== "live")) continue;
      known.add(t.address);
      list.push(t.address);
      grew = true;
    }
  }
  return { space, machine: space?.machine ?? serverOf(space)?.name ?? null, list, front };
}

const OVER = new Set(["failed", "orphaned"]);

const pids = new Map();

async function pidOf(address) {
  if (pids.has(address)) return pids.get(address);
  let pid = Number(terminals().find((t) => t.address === address)?.pid ?? 0);
  if (!pid) {
    try { pid = Number(JSON.parse((await hc(["get", address, "--json"])).stdout).pid ?? 0); } catch {}
  }
  if (pid) pids.set(address, pid);
  return pid;
}

async function corePath() {
  try {
    const core = JSON.parse((await readTextFile(`${appHome()}/settings.json`)) ?? "{}").core;
    if (typeof core === "string" && core) return core.startsWith("~/") ? `${home()}/${core.slice(2)}` : core;
  } catch {}
  return lastLine((await script(CORE, [], { timeout: 5000 })).stdout) || "hc";
}

export default class DactylPorts extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.elastic = new Elastic();
    this.rows = null;
    this.error = null;
    this.busy = new Set();
    this.failed = new Map();
    this.copied = null;
    this.forwards = [];
    this.machines = [];
    this.farTaken = new Set();
    // ports here that a forward was asked for and does not have yet
    this.asked = new Set();
    this.sending = false;
    this.sendError = "";
    this.input = newField(cx, { placeholder: "5173" });
    this.input.on("change", (_e, cx) => { this.sendError = ""; cx.notify(); });
    this.input.on("submit", (_e, cx) => cx.spawn((cx) => this.send(cx)));
    const handle = cx.focus_handle();
    handle.focus();
    this.stops = new Stops(cx, handle);
    this.overlay = props()?.overlay;
    popupOpened("dactyl-ports", this.overlay);
    if (checking()) return;
    cx.spawn(async (cx) => {
      await this.loadMachines();
      await this.takeOver().catch(() => {});
      for (;;) {
        await Promise.all([this.load(), this.refresh()]);
        cx.notify();
        await cx.sleep(this.forwards.some((f) => f.state === "starting" || f.state === "away") ? 1000 : 3000);
      }
    });
  }

  close() {
    popupClosed("dactyl-ports", this.overlay);
  }

  async load() {
    try { await loadServers(); } catch {}
    const { space, machine, list } = session();
    try {
      // a Rex server says itself what listens in each of its terminals
      if (serverOf(space)) {
        this.rows = await rexPorts(list.map((address) => terminals().find((t) => t.address === address)).filter(Boolean));
        this.error = null;
        return;
      }
      if (onWindows(machine)) throw new Error("this needs Linux or macOS");
      const mine = (await Promise.all(list.map(async (address) => ({ address, pid: await pidOf(address) })))).filter((t) => t.pid);
      const r = await script(LIST, mine.map((t) => t.pid), { on: machine, timeout: 10000 });
      if (r.code !== 0) throw new Error(lastLine(r.stderr) || "the list command failed");
      this.farTaken = takenPorts(r.stdout.split("\n").filter((line) => line.startsWith("L ")).map((line) => line.slice(2)).join("\n"));
      const listing = parseListing(r.stdout);
      for (const t of listing.terminals) {
        if (!t.id) for (const [address, pid] of pids) if (pid === t.pid) pids.delete(address);
      }
      this.rows = sessionPorts(listing, mine);
      this.error = null;
    } catch (e) {
      this.rows = [];
      this.error = String(e?.message ?? e);
    }
  }

  async loadMachines() {
    try { this.machines = JSON.parse((await hc(["machine", "ls", "--json"])).stdout).machines ?? []; } catch {}
  }

  async refresh() {
    try {
      const list = parseForwards((await dactyl(["forward", "ls", "--json"], { timeout: 5000 })).stdout);
      if (list) this.forwards = list;
    } catch {}
  }

  find(machine) {
    const server = serverOf(session().space);
    if (server?.name === machine) return server;
    return this.machines.find((m) => m.name === machine);
  }

  nameOf(f) {
    return [...servers(), ...this.machines].find((m) => plainTarget(m.target) === f.target)?.name ?? f.machine;
  }

  // one forward, started by the dactyl command and left running by it
  async start(machine, flag, spec) {
    let entry = this.find(machine);
    if (!entry) {
      await this.loadMachines();
      entry = this.find(machine);
    }
    const network = entry?.network || String(entry?.target ?? "").startsWith("net:");
    const own = !servers().includes(entry) && (await onCore());
    const { server, error } = serverArgument(entry, own);
    if (error) throw new Error(error);
    const core = network && !own ? await corePath() : null;
    const through = core ? (command, args) => ["env", [`REX_DCORE=${core}`, command, ...args]] : undefined;
    const r = await dactyl(["-S", server, "forward", "new", "--detach", "--json", flag, spec], { timeout: PATIENCE }, through);
    if (r.code !== 0) throw new Error(said(r) || "The forward did not start");
    await this.refresh();
  }

  async takeOver() {
    const old = shared(OLD);
    if (!Array.isArray(old) || !old.length) return;
    setShared(OLD, null);
    for (const f of old) {
      await script(STOP, [f.pid, f.state === "ended" ? "" : f.start, f.log], { timeout: 5000 }).catch(() => {});
      if (f.state !== "ended") await this.start(f.machine, "-L", `${f.local}:localhost:${f.remote}`).catch(() => {});
    }
  }

  // forward, send and drop wait on commands, so they take a cx from spawn: a click's own is gone by then
  async forward(machine, row, cx) {
    const key = `${machine}:${row.port}`;
    if (this.busy.has(key)) return;
    let port = null;
    this.busy.add(key);
    this.failed.delete(key);
    cx.notify();
    try {
      if (onWindows()) throw new Error("This needs Linux or macOS on this computer");
      const listening = await script(TAKEN, [], { timeout: 5000 });
      if (listening.code === 127) throw new Error(lastLine(listening.stderr));
      const taken = new Set([...takenPorts(listening.stdout), ...this.asked]);
      for (const f of this.forwards) if (f.here && f.port) taken.add(f.port);
      port = pickPort(row.port, taken);
      if (!port) throw new Error("No free port on this computer");
      this.asked.add(port);
      await this.start(machine, "-L", `${port}:localhost:${row.port}`);
    } catch (e) {
      this.failed.set(key, String(e?.message ?? e));
    }
    this.asked.delete(port);
    this.busy.delete(key);
    cx.notify();
  }

  async send(cx) {
    const { machine } = session();
    if (!machine || this.sending) return;
    const typed = this.input.value();
    const port = typedPort(typed);
    this.sendError = port ? "" : "Type a port number, such as 5173";
    this.sending = Boolean(port);
    cx.notify();
    if (!port) return;
    try {
      if (onWindows()) throw new Error("This needs Linux or macOS on this computer");
      const taken = new Set(this.farTaken);
      const mine = plainTarget(this.find(machine)?.target);
      for (const f of this.forwards) if (!f.here && f.target === mine && f.port) taken.add(f.port);
      const far = pickPort(port, taken);
      if (!far) throw new Error(`No free port on ${machine}`);
      await this.start(machine, "-R", `${far}:localhost:${port}`);
      if (this.input.value() === typed) this.input.set_value("");
    } catch (e) {
      this.sendError = String(e?.message ?? e);
    }
    this.sending = false;
    cx.notify();
  }

  async drop(f, cx) {
    this.forwards = this.forwards.filter((x) => x.id !== f.id);
    cx.notify();
    await dactyl(["forward", "close", f.id], { timeout: 10000 }).catch(() => {});
    await this.refresh();
    cx.notify();
  }

  open(address, cx) {
    const url = `http://${address}`;
    cx.spawn(async (cx) => {
      if (!(await openInBrowser(url))) {
        if (typeof cx.open_url === "function") cx.open_url(url);
        else openOutside(url).catch(() => {});
      }
      closeOverlay(this.overlay);
    });
  }

  copy(id, address, cx) {
    cx.write_to_clipboard(address);
    this.copied = id;
    cx.notify();
    cx.spawn(async (cx) => {
      await cx.sleep(1500);
      if (this.copied === id) this.copied = null;
      cx.notify();
    });
  }

  button(t, id, label, action) {
    this.presses.push(action);
    this.ids.push(id);
    return ringed(div().id(id), id === this.on, t).h(24).px(7).flex().flex_none().items_center().rounded(6).text_size(12).text_color(t.muted)
      .hover((s) => s.bg(t.raised).text_color(t.foreground))
      .active((s) => s.opacity(0.8))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); action(cx); })
      .child(label);
  }

  copyButton(t, id, address) {
    return this.button(t, `${id}-copy`, this.copied === id ? "Copied" : "Copy", (cx) => this.copy(id, address, cx));
  }

  openCopy(t, id, address) {
    return [this.button(t, `${id}-open`, "Open", (cx) => this.open(address, cx)), this.copyButton(t, id, address)];
  }

  label(t, id, text) {
    return h_flex().id(id).w_full().h(26).px(10).items_center().flex_none()
      .child(div().text_size(12).text_color(t.muted).child(text));
  }

  portRow(t, machine, row, fwd) {
    const id = `pt-${row.terminal}-${row.port}`;
    const key = `${machine}:${row.port}`;
    const bound = row.reach === "any" ? "all interfaces" : row.reach === "loopback" ? "" : row.reach;
    const mine = fwd.find((f) => f.here && f.machine && this.nameOf(f) === machine && f.to === row.port && toMachine(f) && !OVER.has(f.state));
    const el = h_flex().id(id).w_full().h(34).px(10).gap(6).items_center().flex_none().rounded(8)
      .hover((s) => s.bg(t.hover))
      .child(div().w(48).flex_none().text_size(13).font_medium().text_color(t.foreground).child(String(row.port)))
      .child(h_flex().flex_1().min_w(0).gap(8).items_center()
        .child(div().truncate().text_size(12.5).text_color(t.muted).child(row.name || "unknown"))
        .when(Boolean(bound), (e) => e.child(div().flex_none().text_size(12).text_color(t.dim).child(bound))));
    if (!machine) return [el.children(this.openCopy(t, id, `${hostFor(row.reach)}:${row.port}`))];
    const out = [];
    if (mine?.state === "active") out.push(el.child(div().flex_none().px(8).text_size(12).text_color(t.dim).child(`localhost:${mine.port}`)));
    else if (mine || this.busy.has(key)) out.push(el.child(div().px(8).flex_none().child(workingDots(t))));
    else if (row.reach === "any" || row.reach === "loopback") out.push(el.child(this.button(t, `${id}-fwd`, "Forward", (cx) => cx.spawn((cx) => this.forward(machine, row, cx)))));
    else out.push(el);
    if (this.failed.has(key)) out.push(this.note(t, `${id}-err`, this.failed.get(key)));
    return out;
  }

  note(t, id, text, color = t.failed ?? t.blocked) {
    return div().id(id).w_full().px(10).pb(6).flex_none().text_size(12).text_color(color).child(text);
  }

  forwardRow(t, f) {
    const id = `pf-${f.id}`;
    const over = OVER.has(f.state);
    const { from, to } = endsOf(f, this.nameOf(f));
    const stop = this.button(t, `${id}-stop`, over ? "Dismiss" : "Stop", (cx) => cx.spawn((cx) => this.drop(f, cx)));
    let el = h_flex().id(id).w_full().h(34).px(10).gap(6).items_center().flex_none().rounded(8)
      .hover((s) => s.bg(t.hover))
      .child(h_flex().flex_1().min_w(0).gap(6).items_center()
        .child(div().flex_none().text_size(13).text_color(over ? t.muted : t.foreground).child(from))
        .child(div().truncate().text_size(12.5).text_color(t.muted).child(`-> ${to}`))
        .when(f.reach === "any", (e) => e.child(div().flex_none().text_size(12).text_color(t.needs ?? t.blocked).child("all interfaces"))));
    if (over) el = el.child(div().flex_none().px(4).text_size(12).text_color(t.dim).child("Ended"));
    else if (f.state !== "active") el = el.child(div().px(8).flex_none().child(workingDots(t)));
    else if (f.port) el = el.children(f.here ? this.openCopy(t, id, from) : [this.copyButton(t, id, `${hostFor(f.reach || "loopback")}:${f.port}`)]);
    const line = stateLine(f, Date.now());
    return [el.child(stop), ...(line ? [this.note(t, `${id}-note`, line, over ? undefined : t.muted)] : [])];
  }

  sendRow(t, machine) {
    const out = [
      this.label(t, "pt-send-label", `Send a port of this computer to ${machine}`),
      h_flex().id("pt-send").w_full().px(10).pb(6).gap(6).items_center().flex_none()
        .child(h_flex().flex_1().min_w(0).h(30).px(10).items_center().rounded(8).bg(t.background).border(1).border_color(t.border)
          .child(field(t, this.input)))
        .child(this.sending ? div().px(8).flex_none().child(workingDots(t)) : this.button(t, "pt-send-go", "Send", (cx) => cx.spawn((cx) => this.send(cx)))),
    ];
    if (this.sendError) out.push(this.note(t, "pt-send-err", this.sendError));
    return out;
  }

  render() {
    // rows come and go above the button tab is on
    this.on = this.ids?.[this.stops.at];
    this.presses = [];
    this.ids = [];
    this.stops.field = session().machine ? this.input : null;
    const panel = this.panel();
    this.stops.at = this.ids.indexOf(this.on);
    return this.stops.on(aboveBar(panel), this.presses).track_focus(this.stops.handle).on_key_down((e, cx) => {
      if (this.stops.key(e, cx) || e.key !== "escape") return;
      cx.stop_propagation();
      closeOverlay(this.overlay);
    });
  }

  panel() {
    const t = onPopover(theme());
    const { space, machine, front } = session();
    const fwd = this.forwards;
    const rows = [];
    const ports = this.rows ?? [];
    const first = ports.filter((r) => r.terminal === front);
    const rest = ports.filter((r) => r.terminal !== front);
    if (this.rows === null) rows.push(div().px(10).py(8).text_size(12).text_color(t.dim).child("Looking for ports..."));
    else if (this.error) rows.push(div().px(10).py(8).text_size(12).text_color(t.muted).child(`Could not list ports: ${this.error}`));
    else if (!ports.length) rows.push(div().px(10).py(8).text_size(12).text_color(t.dim).child(space ? "No ports listening in this session" : "No session is open"));
    if (first.length) rows.push(this.label(t, "pt-first", "Focused pane"), ...first.flatMap((r) => this.portRow(t, machine, r, fwd)));
    if (first.length && rest.length) rows.push(this.label(t, "pt-rest", "Other panes"));
    rows.push(...rest.flatMap((r) => this.portRow(t, machine, r, fwd)));
    if (machine) rows.push(...this.sendRow(t, machine));
    if (fwd.length) {
      rows.push(div().id("pt-div").h(1).my(8).mx(2).bg(t.border).flex_none());
      for (const at of new Set(fwd.map((f) => (f.here ? "this computer" : this.nameOf(f))))) {
        const listed = fwd.filter((f) => (f.here ? "this computer" : this.nameOf(f)) === at);
        rows.push(this.label(t, `pt-fwd-${at}`, `Open on ${at}`), ...listed.flatMap((f) => this.forwardRow(t, f)));
      }
    }
    return this.appear.on(v_flex().id("dactyl-ports")).w(fitWidth(WIDTH)).max_h(fitHeight(560)).p(8).rounded(12).bg(t.popover ?? t.chrome).border(1).border_color(t.border).overflow_hidden()
      .child(h_flex().id("pt-head").w_full().h(30).px(10).gap(8).items_center().flex_none()
        .child(div().flex_1().text_size(13).font_semibold().text_color(t.foreground).child("Ports"))
        .child(div().flex_none().truncate().max_w(200).text_size(12).text_color(t.muted).child(machine ?? "This computer")))
      .child(scrollbar("pt-list", this.elastic.attach(v_flex().id("pt-list").w_full().max_h(fitHeight(510, 50)).overflow_y_scroll()).children(this.elastic.rows(rows)), false, 8));
  }
}
