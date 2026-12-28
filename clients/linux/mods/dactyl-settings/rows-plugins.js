// plugins in the Blocks section: the list, the page of one, and the page shown before one is added
import { notify } from "herdr";
import { listed } from "./dactyl-rexkeys.js";
import { rowId } from "./keys-model.js";
import {
  plugins, unread, loadPlugins, lookAt, addPlugin, infoOf, newerOf, updatePlugin, turnPlugin, setOptions, removePlugin,
  problems, adds, usage, needsText, sentence, newsOf, short,
} from "./dactyl-plugins.js";

const said = (e) => sentence(e?.message ?? e);
const repoOf = (p) => (p.source ?? "").replace(/^https:\/\/(github\.com\/)?/, "");
const pageOf = (p) => (/^https:\/\//.test(p.source ?? "") ? p.source : null);

// one thing at a time: `at` is the row that shows it
function work(screen, cx, at, doing, fn) {
  if (screen.plugBusy) return;
  screen.plugBusy = { at, doing };
  screen.plugError = null;
  cx.notify();
  cx.spawn(async (cx) => {
    try {
      await fn(cx);
    } catch (e) {
      screen.plugError = { at, text: said(e) };
    }
    screen.plugBusy = null;
    cx.notify();
  });
}

const noteOf = (screen, at, rest) => (screen.plugBusy?.at === at ? screen.plugBusy.doing : screen.plugError?.at === at ? screen.plugError.text : rest);
const wrong = (screen, at) => screen.plugError?.at === at && !screen.plugBusy;

const here = (screen) => !screen.pick && !screen.block && (screen.section === "blocks" || screen.query);

function look(screen, cx, at, link, commit) {
  work(screen, cx, at, `Fetching ${link}...`, async (cx) => {
    const found = await lookAt(link, commit);
    if (here(screen)) openSheet(screen, cx, { found, label: found.needs ? "Add, switched off" : "Add and turn on", go: () => add(screen, cx, at, link, found) }, `Add ${found.name}?`);
  });
}

function add(screen, cx, at, link, found) {
  work(screen, cx, at, `Adding ${found.name}...`, async (cx) => {
    const done = await addPlugin(link, found.commit, !found.needs);
    follow(screen, cx, found.name);
    if (done.error) throw new Error(`${found.name} did not load, so it is off`);
    if (done.enabled) notify({ title: `${found.name} is on`, body: newsOf(done.added), level: "success" });
  });
}

function openSheet(screen, cx, sheet, title) {
  screen.openBlock(cx, { title, about: sheet.found.description, sheet });
  screen.sel = sheetRows(screen).length - 1;
  screen.reveal = "top";
  screen.handle.focus();
}

const readmeButton = (link) => (/^https:/.test(link ?? "") ? { type: "button", label: "Open readme", press: (cx) => cx.open_url(link) } : {});

const spelled = (chord) => chord.split(" ").map((c) => c.replace(/-(?=.)/g, "+")).join(" then ");

// what became of the keys a plugin asked for: the ones that work, and the ones something else has
function keysOf(screen, name) {
  const out = { works: [], used: [], asked: 0 };
  for (const b of listed().bindings) {
    if (b.managed !== name || b.mode) continue;
    out.asked++;
    const row = screen.keys.rows().find((r) => r.id === rowId(b.command));
    for (const chord of row?.keys ?? []) if (!out.works.includes(spelled(chord))) out.works.push(spelled(chord));
    for (const w of row?.wants ?? []) if (w.command === b.command && w.titles.length) out.used.push(`${spelled(w.chord)} is already used by ${w.titles.join(", ")}`);
  }
  return out;
}

// the window gives a plugin its keys a moment after it is turned on
const follow = (screen, cx, name) => cx.spawn(async (cx) => {
  for (let i = 0; i < 8; i++) {
    await screen.keys.load();
    cx.notify();
    const p = plugins()?.plugins.find((x) => x.name === name);
    if (!p?.enabled || keysOf(screen, name).asked >= (p.keys ?? []).length) return;
    await cx.sleep(1000);
  }
});

function sheetRows(screen) {
  const { found, label, go, old } = screen.block.sheet;
  const row = (id, title, more) => ({ section: "blocks", id: `sheet-${id}`, title, type: "info", ...more });
  const link = found.readme;
  const cancel = (cx) => screen.back(cx);
  const act = (cx) => { screen.back(cx); go(); };
  return [
    ...problems(found).map(({ readme, ...r }, i) => row(`lacks-${i}`, r.title, { note: r.note, ...(readme ? readmeButton(link) : {}) })),
    ...(old && found.tried && found.tried !== found.commit ? [row("untried", "Newer than the commit tried in Dactyl")] : []),
    row("from", repoOf(found) || found.name, { note: old ? `Commit ${short(old)} -> ${short(found.commit)}` : `Commit ${short(found.commit)}`,
      ...(pageOf(found) ? { type: "button", label: "Open page", press: (cx) => cx.open_url(pageOf(found)) } : {}) }),
    ...adds(found).map((r) => row(r.id, r.title, { note: r.note })),
    row("go", "Runs with your full access. Dactyl does not limit it", { type: "button", pinned: true, label, press: act, aside: { label: "Cancel", press: cancel },
      enter: found.mac_only?.length ? cancel : act }),
  ];
}

const nameWords = (p) => [p.name, p.description, ...["actions", "blocks"].flatMap((k) => (p[k] ?? []).map((x) => x.title))].join(" ");

export function pluginListRows(screen, add_) {
  const now = plugins() ?? {};
  const why = unread();
  if (!now.plugins && !why) return;
  let head, about;
  const group = (title, line) => { [head, about] = screen.query.trim() ? [] : [title, line]; };
  const add = (id, title, control, more) => { add_("blocks", id, title, control, { ...more, head, about }); head = about = undefined; };

  group("Plugins");
  if (why) {
    add("plugin-unread", "Could not read the plugin list", { type: "button", label: "Try again", press: (cx) => work(screen, cx, "plugin-unread", "Reading...", loadPlugins) },
      { note: noteOf(screen, "plugin-unread", sentence(why)), bad: !screen.plugBusy, words: "plugin" });
  }
  if (!now.plugins) return;
  if (now.needs) add("plugin-lua", now.needs, { type: "info" }, { words: "plugin" });
  for (const p of now.plugins) {
    const at = `plugin-${p.name}`;
    const error = p.failed ? (p.enabled ? "It did not load" : "Off, it did not load") : p.error ? sentence(p.error) : null;
    add(at, p.name, { type: "switch", value: p.enabled, set: (cx, on) => turn(screen, cx, at, p, on) }, {
      note: noteOf(screen, at, error ?? [p.description, p.enabled && usage(p, keysOf(screen, p.name).works[0])].filter(Boolean).join("\n")), bad: Boolean(error) || wrong(screen, at),
      aside: { label: "Details", press: (cx) => openPlugin(screen, cx, p.name) }, enter: (cx) => openPlugin(screen, cx, p.name), words: `plugin ${nameWords(p)}`,
    });
  }
  const at = "plugin-add";
  add(at, "Add plugin", {
    type: "pick", shown: "Add", value: undefined, message: "A GitHub link, or owner/repo",
    typed: (q) => (q ? [{ value: q, label: `Add ${q}` }] : []),
    set: (cx, link) => look(screen, cx, at, link),
  }, { note: noteOf(screen, at), bad: wrong(screen, at), words: "install github link block" });

  if (now.more) add("plugin-more", "More plugins", { type: "button", label: "Open page", press: (cx) => cx.open_url(now.more) },
    { note: "A list kept by people who use Rex", words: "plugin community find" });

  group("Tried in Dactyl", `Written for Rex by other people. Each one's main action worked here on ${now.tried_on}. Not a security review.`);
  for (const p of now.tried ?? []) {
    const id = `tried-${p.name}`;
    const lacks = needsText(p.programs);
    add(id, p.name, { type: "button", label: "Add", press: (cx) => look(screen, cx, id, p.source, p.commit) }, {
      note: noteOf(screen, id, [p.about, p.note, lacks].filter(Boolean).join("\n")), bad: wrong(screen, id), words: "plugin tried",
      ...(lacks ? { aside: readmeButton(p.readme) } : {}),
    });
  }

  group("From your Rex setup");
  const have = new Set(now.plugins.map((p) => p.source));
  for (const p of now.from_rex ?? []) {
    const id = `rex-${p.manager ?? ""}-${p.name}`;
    const from = [p.manager ? `Kept by ${p.manager}` : "In your Rex configuration", p.loaded ? "" : "not loaded here"].filter(Boolean).join(", ");
    const can = p.source && !have.has(p.source);
    add(id, p.name, can ? { type: "button", label: "Import", press: (cx) => look(screen, cx, id, p.source, p.commit) } : { type: "info" },
      { note: noteOf(screen, id, from), bad: wrong(screen, id), words: `plugin rex ${p.manager ?? ""}` });
  }
}

function turn(screen, cx, at, p, on) {
  work(screen, cx, at, on ? "Turning on..." : "Turning off...", async (cx) => {
    const done = await turnPlugin(p.name, on);
    follow(screen, cx, p.name);
    if (done.error) throw new Error(done.plugin?.needs ? done.error : "It did not load, so it is off");
    if (on && newsOf(done.added)) notify({ title: `${p.name} is on`, body: newsOf(done.added), level: "success" });
  });
}

function openPlugin(screen, cx, name) {
  const p = plugins()?.plugins.find((x) => x.name === name);
  if (!p) return;
  screen.openBlock(cx, { title: p.name, about: p.description, plugin: p.name });
  cx.spawn(async (cx) => {
    let found;
    try { found = await infoOf(name); } catch { return; }
    if (screen.block?.plugin !== name) return;
    // the new rows come above some of the old ones, and the chosen row stays the same one
    const at = screen.pick ? screen.pick.back : screen;
    const id = !at.query && pluginPage(screen)[at.sel]?.id;
    screen.block = { ...screen.block, found };
    if (id) at.sel = pluginPage(screen).findIndex((r) => r.id === id);
    cx.notify();
  });
}

// once it is on, what it added is known better than what its files say
function factsOf(p, found) {
  const real = Object.fromEntries(["actions", "blocks", "keys"].filter((k) => p[k]?.length).map((k) => [k, p[k]]));
  return { ...found, ...real, needs: null };
}

function pluginPage(screen) {
  const p = plugins()?.plugins.find((x) => x.name === screen.block.plugin);
  if (!p) return [];
  const row = (id, title, more) => ({ section: "blocks", id: `one-${id}`, title, type: "info", note: noteOf(screen, `one-${id}`), bad: wrong(screen, `one-${id}`), ...more });
  const found = factsOf(p, screen.block.found);
  const options = Object.keys(p.options ?? {}).length ? JSON.stringify(p.options) : "";
  const rows = [
    row("on", "On", { type: "switch", value: p.enabled, set: (cx, on) => turn(screen, cx, "one-on", p, on), note: noteOf(screen, "one-on", p.failed || !p.error ? undefined : sentence(p.error)), bad: Boolean(p.error) || wrong(screen, "one-on") }),
    ...(p.failed ? [row("failed", "It did not load", { note: p.error, bad: true })] : []),
    ...problems(found).map(({ readme, ...r }, i) => row(`lacks-${i}`, r.title, { note: r.note, ...(readme ? readmeButton(found.readme) : {}) })),
    row("commit", `Commit ${short(p.commit)}`, { type: "button", label: "Check for update", press: (cx) => newer(screen, cx, p),
      note: noteOf(screen, "one-commit", screen.block.fresh ? "Up to date" : p.ref ? `From ${p.ref}` : undefined) }),
  ];
  if (pageOf(p)) rows.push(row("source", "Source", { type: "button", label: "Open page", press: (cx) => cx.open_url(p.source), note: repoOf(p) }));
  const keys = keysOf(screen, p.name);
  for (const r of adds(found)) {
    if (r.id !== "keys" || !p.enabled || !keys.asked) rows.push(row(r.id, r.id === "keys" && p.enabled ? "Keys" : r.title, { note: r.note }));
    else rows.push(row("keys", "Keys", { note: [keys.works.join(", "), ...keys.used].filter(Boolean).join("\n") || "None are set",
      ...(keys.used.length ? { type: "button", label: "Change", press: (cx) => screen.go(cx, "keyboard") } : {}) }));
  }
  rows.push(
    row("options", "Options", {
      type: "pick", value: options, text: options, shown: "Set", note: noteOf(screen, "one-options", options || undefined), message: 'A JSON object, such as {"key": "ctrl+o"}. The names are in the plugin\'s readme',
      typed: (q) => [{ value: q, label: q ? `Use ${q}` : "None" }],
      set: (cx, v) => work(screen, cx, "one-options", "Saving...", () => setOptions(p.name, v || "{}")),
    }),
    row("remove", "Delete its files and options", { type: "button", label: "Remove", press: (cx) => screen.openPick(cx, {
      title: `Remove ${p.name}?`, message: "Its files and options are deleted.", confirm: true, value: "no",
      typed: () => [{ value: "no", label: "Cancel" }, { value: "yes", label: "Remove" }],
      set: (cx, v) => { if (v === "yes") work(screen, cx, "one-remove", "Removing...", async (cx) => { await removePlugin(p.name); if (screen.block?.plugin === p.name) screen.back(cx); }); },
    }) }),
  );
  return rows;
}

function newer(screen, cx, p) {
  work(screen, cx, "one-commit", "Checking...", async (cx) => {
    const got = await newerOf(p.name);
    if (screen.block?.plugin !== p.name || screen.pick) return;
    if (got.new === got.old) { screen.block = { ...screen.block, fresh: true }; return; }
    const go = () => work(screen, cx, `plugin-${p.name}`, "Updating...", async (cx) => {
      const done = await updatePlugin(p.name, got.new);
      follow(screen, cx, p.name);
      if (done.error) throw new Error("The new version did not load, so it is off");
      notify({ title: `${p.name} updated to ${short(got.new)}`, level: "success" });
    });
    screen.back(cx);
    openSheet(screen, cx, { found: got.plugin, old: got.old, label: "Update", go }, `Update ${p.name}?`);
  });
}

export const isPluginPage = (block) => Boolean(block?.plugin || block?.sheet);
export const pluginPageRows = (screen) => (screen.block.sheet ? sheetRows(screen) : pluginPage(screen));

// asked is what the palette opened settings for: "add", or a plugin and the row of its page to press
export const loadPluginRows = (screen, cx, asked) => cx.spawn(async (cx) => {
  if (await loadPlugins()) cx.notify();
  if (!asked.plugin || !here(screen)) return;
  if (asked.plugin === "add") return screen.act(cx, screen.rows().find((r) => r.id === "plugin-add"));
  openPlugin(screen, cx, asked.plugin);
  if (asked.press && screen.block) screen.act(cx, pluginPage(screen).find((r) => r.id === `one-${asked.press}`));
});
