// plugins in the Blocks section: the list, the page of one, and the page shown before one is added
import { notify } from "herdr";
import { plugins, loadPlugins, lookAt, addPlugin, infoOf, newerOf, updatePlugin, turnPlugin, setOptions, removePlugin, sayings, newsOf, short } from "./dactyl-plugins.js";

const said = (e) => String(e?.message ?? e);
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
  work(screen, cx, at, `Adding ${found.name}...`, async () => {
    const done = await addPlugin(link, found.commit, !found.needs);
    if (done.error) throw new Error(`${found.name} did not load, so it is off. ${done.error}`);
    if (done.enabled) notify({ title: `${found.name} is on`, body: newsOf(done.added), level: "success" });
  });
}

function openSheet(screen, cx, sheet, title) {
  screen.openBlock(cx, { title, about: sheet.found.description, sheet });
  screen.sel = sheetRows(screen).length - 1;
  screen.reveal = "top";
  screen.handle.focus();
}

function sheetRows(screen) {
  const { found, label, go, old } = screen.block.sheet;
  const row = (id, title, more) => ({ section: "blocks", id: `sheet-${id}`, title, type: "info", ...more });
  const link = found.readme;
  const cancel = (cx) => screen.back(cx);
  const act = (cx) => { screen.back(cx); go(); };
  const needs = (found.programs ?? []).some((p) => !p.installed) && /^https:/.test(link ?? "");
  return [
    row("from", repoOf(found) || found.name, { note: old ? `Commit ${short(old)} -> ${short(found.commit)}` : `Commit ${short(found.commit)}`,
      ...(pageOf(found) ? { type: "button", label: "Open page", press: (cx) => cx.open_url(pageOf(found)) } : {}) }),
    ...sayings(found).map(([title, what], i) => row(`say-${i}`, title, { note: what,
      ...(needs && title.startsWith("Not installed") ? { type: "button", label: "Open readme", press: (cx) => cx.open_url(link) } : {}) })),
    row("go", "A plugin can run programs as you", { type: "button", pinned: true, label, press: act, aside: { label: "Cancel", press: cancel },
      enter: found.mac_only?.length ? cancel : act }),
  ];
}

const nameWords = (p) => [p.name, p.description, ...["actions", "blocks"].flatMap((k) => (p[k] ?? []).map((x) => x.title))].join(" ");

export function pluginListRows(screen, add_) {
  const now = plugins();
  if (!now) return;
  let head, about;
  const group = (title, line) => { [head, about] = screen.query.trim() ? [] : [title, line]; };
  const add = (id, title, control, more) => { add_("blocks", id, title, control, { ...more, head, about }); head = about = undefined; };

  group("Plugins");
  for (const p of now.plugins) {
    const at = `plugin-${p.name}`;
    const error = p.error ? (p.enabled || now.needs ? p.error : `Off, it did not load. ${p.error}`) : null;
    add(at, p.name, { type: "switch", value: p.enabled, set: (cx, on) => turn(screen, cx, at, p, on) }, {
      note: noteOf(screen, at, error ?? [p.description, `Commit ${short(p.commit)}`].filter(Boolean).join("\n")), bad: Boolean(error) || wrong(screen, at),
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
    { note: "A list kept by people who use Rex. Most were not tried in Dactyl", words: "plugin community find" });

  group("Tested", `Written for Rex, and worked unchanged when tried in Dactyl on ${now.tested_on}`);
  for (const p of now.tested ?? []) {
    const id = `tested-${p.name}`;
    const gone = p.programs.filter((x) => !x.installed).map((x) => x.name).join(", ");
    const note = [`Commit ${short(p.commit)}`, p.note, p.own_setup && "Its own program sets it up", gone && `Not installed on this computer: ${gone}`].filter(Boolean).join("\n");
    add(id, p.name, p.own_setup ? { type: "button", label: "Open readme", press: (cx) => cx.open_url(p.readme) }
      : { type: "button", label: "Add", press: (cx) => look(screen, cx, id, p.source, p.commit) },
    { note: noteOf(screen, id, note), bad: wrong(screen, id), words: "plugin tested" });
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
  work(screen, cx, at, on ? "Turning on..." : "Turning off...", async () => {
    const done = await turnPlugin(p.name, on);
    if (done.error) throw new Error(done.plugin?.needs ? done.error : `It did not load, so it is off. ${done.error}`);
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
  const options = Object.keys(p.options ?? {}).length ? JSON.stringify(p.options) : "";
  const rows = [
    row("on", "On", { type: "switch", value: p.enabled, set: (cx, on) => turn(screen, cx, "one-on", p, on), note: noteOf(screen, "one-on", p.error), bad: Boolean(p.error) || wrong(screen, "one-on") }),
    row("commit", `Commit ${short(p.commit)}`, { type: "button", label: "Check for update", press: (cx) => newer(screen, cx, p),
      note: noteOf(screen, "one-commit", screen.block.fresh ? "Up to date" : p.ref ? `From ${p.ref}` : undefined) }),
  ];
  if (pageOf(p)) rows.push(row("source", "Source", { type: "button", label: "Open page", press: (cx) => cx.open_url(p.source), note: repoOf(p) }));
  sayings(factsOf(p, screen.block.found)).forEach(([title, note], i) => rows.push(row(`say-${i}`, title, { note })));
  rows.push(
    row("options", "Options", {
      type: "pick", value: options, text: options, shown: options || "None", message: 'A JSON object, such as {"key": "ctrl+o"}. The names are in the plugin\'s readme',
      typed: (q) => [{ value: q, label: q ? `Use ${q}` : "None" }],
      set: (cx, v) => work(screen, cx, "one-options", "Saving...", () => setOptions(p.name, v || "{}")),
    }),
    row("remove", "Remove", { type: "button", label: "Remove", press: (cx) => screen.openPick(cx, {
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
    const go = () => work(screen, cx, `plugin-${p.name}`, "Updating...", async () => {
      const done = await updatePlugin(p.name, got.new);
      if (done.error) throw new Error(`The new version did not load, so it is off. ${done.error}`);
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
