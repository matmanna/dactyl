// the rows for dactyl-core's config, sounds, notifications and terminal text
import { exec, appHome, readTextFile, notify, playSound, pickFiles, shared, setShared } from "herdr";
import { range } from "./model.js";

const HISTORY = [1, 5, 10, 25, 50, 100];
const ONE_BOLD = ["JetBrains Mono", "Geist Mono"];
const NOT_SHELLS = ["rbash", "git-shell", "systemd-home-fallback-shell", "nologin", "false"];
const script = () => `${appHome()}/mods/dactyl-settings/coreconfig.py`;
const silent = () => `${appHome()}/mods/dactyl-settings/silent.mp3`;
const base = (path) => path.split("/").pop();

async function core(args) {
  const r = await exec("python3", ["-I", script(), ...args]);
  if (r.code !== 0) throw new Error(r.stderr.trim().split("\n").pop());
  return JSON.parse(r.stdout);
}

export async function loadTerminalRows(screen) {
  try { screen.core = await core(["get"]); } catch { screen.core = null; }
  try {
    const seen = new Set();
    screen.shells = ((await readTextFile("/etc/shells")) ?? "").split("\n").map((l) => l.trim())
      .filter((l) => l.startsWith("/") && !NOT_SHELLS.includes(base(l)) && !seen.has(base(l)) && seen.add(base(l)));
  } catch { screen.shells = []; }
}

function saveCore(screen, cx, key, value) {
  screen.core = { ...screen.core, [key]: value };
  screen.writing = screen.writing
    .then(async () => { screen.core = await core(["set", key, JSON.stringify(value ?? null)]); })
    .catch(async (e) => {
      notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
      try { screen.core = await core(["get"]); } catch {}
    });
  screen.writing.then(() => cx.notify());
  cx.notify();
}

// only what is turned off is kept, so a new kind of notice starts on
export function withChoice(prefs, key, on) {
  const next = { ...(prefs ?? {}) };
  if (on) delete next[key];
  else next[key] = false;
  return next;
}

export function soundChoices(now, silentPath) {
  const custom = now && now !== silentPath;
  return [
    { value: "default", label: "Default" },
    { value: silentPath, label: "Silent" },
    ...(custom ? [{ value: now, label: now.split("/").pop() }] : []),
    { value: "choose", label: "Choose an MP3 file" },
  ];
}

export function shellChoices(shells, now) {
  const mine = now?.length === 1 ? now[0] : now?.join(" ");
  const all = mine && !shells.includes(mine) ? [...shells, mine] : shells;
  return [{ value: undefined, label: "Your login shell" }, ...all.map((s) => ({ value: s, label: s }))];
}

async function chooseSound(screen, cx, kind) {
  try {
    const [file] = (await pickFiles({ prompt: "Use sound" })) ?? [];
    if (!file) return;
    if (!/\.mp3$/i.test(file)) return void notify({ title: "Pick an MP3 file", level: "warning" });
    screen.save(cx, `sounds.${kind}`, file);
    await screen.writing;
    playSound(kind);
  } catch (e) {
    notify({ title: "Could not choose a file", body: String(e?.message ?? e), level: "error" });
  }
}

export function terminalRows(screen, add, { toggle, step, pick, button }) {
  const c = screen.core;
  if (c?.editable) {
    const mb = c.history_mb ?? 5;
    add("terminal", "history", "History kept per terminal", pick(mb, `${mb} MB`, HISTORY.map((v) => ({ value: v, label: `${v} MB` })),
      (cx, v) => saveCore(screen, cx, "history_mb", v === 5 ? null : v)),
    { note: "For new terminals. Scrolling in the window has its own limit", words: "scrollback lines buffer memory" });
    add("terminal", "restore_screen", "Show the old screen after a restart", toggle(c.restore_screen ?? false, (cx, on) => saveCore(screen, cx, "restore_screen", on)),
      { words: "restore resume scrollback history" });
    add("terminal", "relaunch", "Start programs again after a restart", toggle(c.relaunch, (cx, on) => saveCore(screen, cx, "relaunch", on)),
      { note: "Coding agents, and programs the file lists", words: "restore resume relaunch agents" });
    const now = c.shell ?? undefined;
    add("terminal", "shell", "Default shell", pick(now && (now.length === 1 ? now[0] : now.join(" ")), now ? base(now[0]) : "Login shell",
      shellChoices(screen.shells ?? [], now), (cx, v) => saveCore(screen, cx, "shell", v === undefined ? null : v === now?.join(" ") ? now : [v])),
    { note: "For new terminals on this computer", words: "bash zsh fish program" });
  }
  if (c?.exists) add("terminal", "core_config", "Scrollback and restore file", button("Edit file", (cx) => screen.edit(cx, "dactyl-core config", c.path)),
    { note: c.error ? "This file has an error, so fix it here first" : undefined, words: "config history resume relaunch toml" });

  // the bundled fonts have one bold face, so the weight changes nothing with them
  if (!ONE_BOLD.includes(screen.live("font", "JetBrains Mono"))) {
    add("terminal", "bold_weight", "Bold text weight", step(Number(screen.live("font_weight_bold", 700)), range(100, 900, 100),
      (cx, v) => screen.save(cx, "font_weight_bold", v === 700 ? undefined : v)), { words: "font thick heavy" });
  }
  add("terminal", "rtl", "Right-to-left text", toggle(screen.live("terminal_rtl", false), (cx, on) => screen.save(cx, "terminal_rtl", on || undefined)),
    { note: "Experimental. Programs that reorder it themselves show it reversed", words: "rtl arabic hebrew persian bidi" });
  add("terminal", "task_titles", "Name agent tabs after their task", toggle(shared("dactyl.tabs.task") !== false, (cx, on) => {
    setShared("dactyl.tabs.task", on);
    cx.notify();
  }), { words: "tab title program agent name" });
  add("terminal", "links_pane", "Open links in a browser pane", toggle(shared("dactyl.links.pane") !== false, (cx, on) => {
    setShared("dactyl.links.pane", on);
    cx.notify();
  }), { note: "Ctrl-click on a link, Ports and Quick Look open pages beside the terminal. Off uses your own browser", words: "browser web page url localhost preview chrome link click" });

  const sounds = screen.person.sounds ?? {};
  const quiet = silent();
  for (const [kind, title] of [["blocked", "Sound when an agent needs you"], ["done", "Sound when an agent finishes"]]) {
    const now = sounds[kind];
    const options = soundChoices(now, quiet);
    add("notifications", `sound_${kind}`, title, pick(now ?? "default", options.find((o) => o.value === (now ?? "default")).label, options, (cx, v) => {
      if (v === "choose") return void cx.spawn((cx) => chooseSound(screen, cx, kind));
      screen.save(cx, `sounds.${kind}`, v === "default" ? undefined : v);
      screen.writing.then(() => playSound(kind));
    }), { words: "audio alert mp3 file mute silent finished done blocked" });
  }
  const prefs = shared("dactyl.notify") ?? {};
  const notice = (id, key, title, note, words) => add("notifications", id, title, toggle(prefs[key] !== false, (cx, on) => {
    setShared("dactyl.notify", withChoice(shared("dactyl.notify"), key, on));
    cx.notify();
  }), { note, words });
  notice("notify_needs", "needs", "Notify when an agent needs you", undefined, "alert blocked permission question");
  notice("notify_done", "done", "Notify when an agent finishes", undefined, "alert done complete");
  notice("notify_desktop", "desktop", "Desktop notifications", "While Dactyl is in the background", "system alert notify-send popup");
  notice("notify_window", "window", "Notifications in the window", "While Dactyl is in front", "toast popup corner focus");
  add("notifications", "notify_test", "Test a desktop notification", button("Send", async () => {
    try {
      const r = await exec("notify-send", ["--app-name=Dactyl", `--icon=${appHome()}/dactyl/icons/app.png`, "--", "Dactyl", "Test notification"]);
      if (r.code !== 0) throw new Error(r.stderr.trim());
    } catch (e) {
      notify({ title: "Not sent", body: String(e?.message ?? e), level: "error" });
    }
  }), { words: "alert system" });
}
