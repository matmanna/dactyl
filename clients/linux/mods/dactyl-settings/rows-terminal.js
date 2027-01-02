import { MODE, placeMode } from "./dactyl-tabplace.js";
// the rows for dactyl-core's config, sounds, notifications and terminal text
import { exec, appHome, readTextFile, notify, playSound, pickFiles, shared, setShared } from "herdr";
import { dactyl, lastLine } from "./dactyl-command.js";
import { range } from "./model.js";
import { testOutside } from "./dactyl-desktop.js";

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

export async function loadTerminalRows(screen, cx) {
  try { screen.core = await core(["get"]); } catch { screen.core = null; }
  // it reads every block type, which can take a moment
  links().then((found) => { screen.links = found; }, () => { screen.links = null; }).then(() => cx?.notify());
  try {
    const seen = new Set();
    screen.shells = ((await readTextFile("/etc/shells")) ?? "").split("\n").map((l) => l.trim())
      .filter((l) => l.startsWith("/") && !NOT_SHELLS.includes(base(l)) && !seen.has(base(l)) && seen.add(base(l)));
  } catch { screen.shells = []; }
}

async function links(...change) {
  const r = await dactyl(["links", ...change, "--json"], { timeout: 20000 });
  if (r.code !== 0) throw new Error(lastLine(r));
  return JSON.parse(r.stdout);
}

export const linksWith = (now, key, value) => ({ ...now,
  [key]: key === "new" ? value === "on" : key === "pane" || key === "outside" ? value.split(",").map((s) => s.trim()).filter(Boolean) : value });

function saveLinks(screen, cx, key, value) {
  // with nothing on its way, what shows is what is saved
  if (!screen.linksLeft) screen.linksSaved = screen.links;
  screen.linksLeft = (screen.linksLeft ?? 0) + 1;
  // the command takes a moment, and the row would show the old value until it is back
  screen.links = linksWith(screen.links, key, value);
  screen.writing = screen.writing
    .then(async () => { screen.linksSaved = await links(key, value); })
    .catch(async (e) => {
      notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
      try { screen.linksSaved = await links(); } catch {}
    })
    .then(() => {
      screen.linksLeft -= 1;
      // a later change still on its way keeps what its row shows
      if (!screen.linksLeft) screen.links = screen.linksSaved;
    });
  screen.writing.then(() => cx.notify());
  cx.notify();
}

const TYPED = "another program";
const PAGES = "dev.dactyl.browser";
const CLICKS = [["none", "None"], ["localhost", "Localhost only"], ["listed", "Localhost and listed sites"], ["all", "All"]];

function linkRows(screen, add, { pick, toggle }) {
  const now = screen.links;
  if (!now) return;
  // only a links.json from before this setting asks for its list without localhost
  const clicks = [...CLICKS, ...(now.click === "only-listed" ? [["only-listed", "Listed sites only"]] : [])].map(([value, label]) => ({ value, label }));
  const listed = now.click === "listed" || now.click === "only-listed";
  add("terminal", "links_open", "Links that open in a browser pane", pick(now.click, clicks.find((c) => c.value === now.click)?.label ?? now.click, clicks,
    (cx, v) => saveLinks(screen, cx, "click", v)),
  { note: now.problems[0] ?? (listed || now.click === "localhost" ? "Other links open in your own browser" : undefined), bad: now.problems.length > 0, words: "open web links page url localhost preview chrome click ports quick look" });
  const list = (key, title, note, words) => {
    const text = now[key].join(", ");
    add("terminal", `links_${key}`, title, {
      ...pick(text, text || "None", null, (cx, v) => saveLinks(screen, cx, key, v)), text,
      message: "Separate more than one with a comma. example.com also covers its subdomains",
      typed: (q) => [{ value: q, label: q ? `Use ${q}` : "None" }],
    }, { note, words });
  };
  if (listed) list("pane", "Listed sites", undefined, "web links rule browser pane host domain");
  if (now.click === "all" || now.outside.length) list("outside", "Sites that always open in my own browser", "Such as accounts.google.com, to sign in with the logins you have there", "web links rule always outside login host domain");
  if (now.click !== "none") {
    add("terminal", "links_new", "Open a new pane when the tab has none", toggle(now.new, (cx, on) => saveLinks(screen, cx, "new", on ? "on" : "off")),
      { note: "Off opens the link in your own browser instead", words: "web links browser pane reuse split" });
  }

  const program = now.open === "outside" ? PAGES : now.open;
  const choices = now.choices.filter((c) => c.value !== "outside");
  const known = choices.find((c) => c.value === program);
  const options = [...choices.map((c) => ({ value: c.value, label: c.title })),
    ...(known ? [] : [{ value: program, label: program }]), { value: TYPED, label: "Another program..." }];
  const command = {
    section: "terminal", id: "links_command", title: "Open browser panes with another program", value: null, text: known ? "" : program,
    message: "Type its command. {url} stands for the address",
    typed: (q) => (q ? [{ value: q, label: `Use ${q}` }] : []), set: (cx, v) => saveLinks(screen, cx, "open", v),
  };
  add("terminal", "links_program", "Open browser panes with", pick(program, known?.title ?? program, options, (cx, v) => {
    if (v === TYPED) screen.openPick(cx, command);
    else saveLinks(screen, cx, "open", v);
  }), { words: "web links page url program block chrome" });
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
  const places = [{ value: undefined, label: "Program or agent task" }, { value: "folder", label: "Worktree folder" }, { value: "branch", label: "Git branch" }];
  const place = placeMode() ?? undefined;
  add("terminal", "tab_names", "Tab names", pick(place, places.find((p) => p.value === place).label, places, (cx, v) => {
    setShared(MODE, v ?? null);
    cx.notify();
  }), { words: "title worktree folder git branch name tabs" });
  add("terminal", "task_titles", "Name agent tabs after their task", toggle(shared("dactyl.tabs.task") !== false, (cx, on) => {
    setShared("dactyl.tabs.task", on);
    cx.notify();
  }), { words: "tab title program agent name" });
  linkRows(screen, add, { pick, toggle });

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
      await testOutside({ title: "Dactyl", body: "Test notification" });
    } catch (e) {
      notify({ title: "Not sent", body: String(e?.message ?? e), level: "error" });
    }
  }), { words: "alert system" });
}
