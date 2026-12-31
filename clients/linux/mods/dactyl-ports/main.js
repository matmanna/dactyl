import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { spaces, panes, terminals, focused, theme, exec, hc, appHome, home, checking, readTextFile, closeOverlay, props, shared, setShared } from "herdr";
import { workingDots, aboveBar } from "./dactyl-status.js";
import { serverOf, loadServers, rexPorts } from "./dactyl-rexhost.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { Elastic } from "./dactyl-scroll.js";
import { LIST, START, STATUS, STOP, TAKEN, CORE, parseListing, sessionPorts, hostFor, forwardCommand, pickLocalPort, parseStatus, reconcile, takenPorts, lastLine } from "./ports.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { openInBrowser } from "./dactyl-web.js";
import { onWindows } from "./dactyl-host.js";
import { openOutside } from "./dactyl-desktop.js";

const KEY = "dactyl.ports.forwards";
const WIDTH = 380;

const forwards = () => (Array.isArray(shared(KEY)) ? shared(KEY) : []);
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
    this.overlay = props()?.overlay;
    popupOpened("dactyl-ports", this.overlay);
    if (checking()) return;
    cx.spawn(async (cx) => {
      for (;;) {
        await Promise.all([this.load(), this.refresh()]);
        cx.notify();
        await cx.sleep(forwards().some((f) => f.state === "starting") ? 600 : 3000);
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

  async refresh() {
    const live = forwards().filter((f) => f.state !== "ended");
    if (!live.length) return;
    let status;
    try { status = parseStatus((await script(STATUS, live.map((f) => `${f.pid}:${f.local}:${f.log}`), { timeout: 5000 })).stdout); } catch { return; }
    const before = forwards();
    const { next, stop } = reconcile(before, status, Date.now());
    for (const f of stop) await script(STOP, [f.pid, f.start, f.log]).catch(() => {});
    if (JSON.stringify(next) !== JSON.stringify(before)) setShared(KEY, next);
  }

  // forward and drop wait on commands, so they take a cx from spawn: a click's own is gone by then
  async forward(machine, row, cx) {
    const server = serverOf(session().space);
    const key = `${machine}:${row.port}`;
    if (this.busy.has(key)) return;
    this.busy.add(key);
    this.failed.delete(key);
    cx.notify();
    try {
      if (onWindows()) throw new Error("This needs Linux or macOS on this computer");
      const listed = server ? [{ name: server.name, target: server.target }] : JSON.parse((await hc(["machine", "ls", "--json"])).stdout).machines ?? [];
      const listening = await script(TAKEN, [], { timeout: 5000 });
      if (listening.code === 127) throw new Error(lastLine(listening.stderr));
      const taken = takenPorts(listening.stdout);
      for (const f of forwards()) if (f.state !== "ended") taken.add(f.local);
      const local = pickLocalPort(row.port, taken);
      if (!local) throw new Error("No free port on this computer");
      const cmd = forwardCommand(listed.find((m) => m.name === machine), local, row.port, await corePath());
      if (cmd.error) throw new Error(cmd.error);
      const log = `${appHome()}/dactyl/forwards/${Date.now()}-${local}.log`;
      const started = await script(START, [log, ...cmd.argv], { timeout: 5000 });
      const pid = Number(started.stdout.trim());
      if (!pid) throw new Error(lastLine(started.stderr) || "The forward did not start");
      const first = parseStatus((await script(STATUS, [`${pid}:${local}:${log}`], { timeout: 5000 })).stdout).get(pid);
      const record = { pid, start: first?.start ?? "", machine, remote: row.port, local, method: cmd.method, log, at: Date.now(), state: "starting", error: null };
      const { next } = reconcile([record], new Map(first ? [[pid, first]] : []), Date.now());
      setShared(KEY, [...forwards(), ...next]);
    } catch (e) {
      this.failed.set(key, String(e?.message ?? e));
    }
    this.busy.delete(key);
    cx.notify();
  }

  // only a pid this mod stored, and only while its start time still matches
  async drop(f, cx) {
    await script(STOP, [f.pid, f.state === "ended" ? "" : f.start, f.log], { timeout: 5000 }).catch(() => {});
    setShared(KEY, forwards().filter((x) => !(x.pid === f.pid && x.at === f.at)));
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

  copy(address, cx) {
    cx.write_to_clipboard(address);
    this.copied = address;
    cx.notify();
    cx.spawn(async (cx) => {
      await cx.sleep(1500);
      if (this.copied === address) this.copied = null;
      cx.notify();
    });
  }

  button(t, id, label, action) {
    return div().id(id).h(24).px(8).flex().flex_none().items_center().rounded(6).text_size(12).text_color(t.muted).cursor_pointer()
      .hover((s) => s.bg(t.raised).text_color(t.foreground))
      .active((s) => s.opacity(0.8))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); action(cx); })
      .child(label);
  }

  openCopy(t, id, address) {
    return [
      this.button(t, `${id}-open`, "Open", (cx) => this.open(address, cx)),
      this.button(t, `${id}-copy`, this.copied === address ? "Copied" : "Copy", (cx) => this.copy(address, cx)),
    ];
  }

  label(t, id, text) {
    return h_flex().id(id).w_full().h(26).px(10).items_center().flex_none()
      .child(div().text_size(12).text_color(t.muted).child(text));
  }

  portRow(t, machine, row, fwd) {
    const id = `pt-${row.terminal}-${row.port}`;
    const key = `${machine}:${row.port}`;
    const bound = row.reach === "any" ? "all interfaces" : row.reach === "loopback" ? "" : row.reach;
    const mine = fwd.find((f) => f.machine === machine && f.remote === row.port && f.state !== "ended");
    const el = h_flex().id(id).w_full().h(34).px(10).gap(6).items_center().flex_none().rounded(8)
      .hover((s) => s.bg(t.hover))
      .child(div().w(48).flex_none().text_size(13).font_medium().text_color(t.foreground).child(String(row.port)))
      .child(h_flex().flex_1().min_w(0).gap(8).items_center()
        .child(div().truncate().text_size(12.5).text_color(t.muted).child(row.name || "unknown"))
        .when(Boolean(bound), (e) => e.child(div().flex_none().text_size(12).text_color(t.dim).child(bound))));
    if (!machine) return [el.children(this.openCopy(t, id, `${hostFor(row.reach)}:${row.port}`))];
    const out = [];
    if (mine?.state === "active") out.push(el.child(div().flex_none().px(8).text_size(12).text_color(t.dim).child(`localhost:${mine.local}`)));
    else if (mine || this.busy.has(key)) out.push(el.child(div().px(8).flex_none().child(workingDots(t))));
    else if (row.reach === "any" || row.reach === "loopback") out.push(el.child(this.button(t, `${id}-fwd`, "Forward", (cx) => cx.spawn((cx) => this.forward(machine, row, cx)))));
    else out.push(el);
    if (this.failed.has(key)) out.push(this.note(t, `${id}-err`, this.failed.get(key)));
    return out;
  }

  note(t, id, text) {
    return div().id(id).w_full().px(10).pb(6).flex_none().text_size(12).text_color(t.failed ?? t.blocked).child(text);
  }

  forwardRow(t, f) {
    const id = `pf-${f.pid}-${f.at}`;
    const address = `localhost:${f.local}`;
    const el = h_flex().id(id).w_full().h(34).px(10).gap(6).items_center().flex_none().rounded(8)
      .hover((s) => s.bg(t.hover))
      .child(h_flex().flex_1().min_w(0).gap(6).items_center()
        .child(div().flex_none().text_size(13).text_color(f.state === "ended" ? t.muted : t.foreground).child(address))
        .child(div().truncate().text_size(12.5).text_color(t.muted).child(`-> ${f.machine}:${f.remote}`)));
    if (f.state === "starting") return [el.child(div().px(8).flex_none().child(workingDots(t))).child(this.button(t, `${id}-stop`, "Stop", (cx) => cx.spawn((cx) => this.drop(f, cx))))];
    if (f.state === "active") return [el.children([...this.openCopy(t, id, address), this.button(t, `${id}-stop`, "Stop", (cx) => cx.spawn((cx) => this.drop(f, cx)))])];
    const out = [el.child(div().flex_none().px(4).text_size(12).text_color(t.dim).child("Ended")).child(this.button(t, `${id}-rm`, "Dismiss", (cx) => cx.spawn((cx) => this.drop(f, cx))))];
    if (f.error) out.push(this.note(t, `${id}-err`, f.error));
    return out;
  }

  render() {
    return aboveBar(this.panel());
  }

  panel() {
    const t = onPopover(theme());
    const { space, machine, front } = session();
    const fwd = forwards();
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
    if (fwd.length) {
      rows.push(div().id("pt-div").h(1).my(8).mx(2).bg(t.border).flex_none());
      rows.push(this.label(t, "pt-fwd", "Forwards"), ...fwd.flatMap((f) => this.forwardRow(t, f)));
    }
    return this.appear.on(v_flex().id("dactyl-ports")).w(WIDTH).max_h(560).p(8).rounded(12).bg(t.popover ?? t.chrome).border(1).border_color(t.border).overflow_hidden()
      .child(h_flex().id("pt-head").w_full().h(30).px(10).gap(8).items_center().flex_none()
        .child(div().flex_1().text_size(13).font_semibold().text_color(t.foreground).child("Ports"))
        .child(div().flex_none().truncate().max_w(200).text_size(12).text_color(t.muted).child(machine ?? "This computer")))
      .child(this.elastic.attach(v_flex().id("pt-list").w_full().max_h(510).overflow_y_scroll()).children(this.elastic.rows(rows)));
  }
}
