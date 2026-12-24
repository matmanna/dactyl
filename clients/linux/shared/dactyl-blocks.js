// the block types `dactyl block types --json` lists, shaped for menus

const SHELL = "com.superlogical.terminal.shell";
const UNAVAILABLE = {
  plugin_crashed: ["Crashed", "Its plugin crashed. Try again in a few seconds."],
  plugin_failed: ["Stopped", "Its plugin kept crashing and was stopped."],
  plugin_disabled: ["Turned off", "Its plugin is turned off in init.lua."],
};

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const quoted = (s) => `'${s.replace(/'/g, "'\\''")}'`;
const named = (flavor) => flavor.split(".").pop().replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

// null when the text is not the list, so a failed read keeps what was shown before
export function parseBlocks(text) {
  let doc;
  try { doc = JSON.parse(text); } catch { return null; }
  if (!Array.isArray(doc?.block_types)) return null;
  const schemas = new Map();
  for (const c of Array.isArray(doc.creators) ? doc.creators : []) {
    for (const f of c?.flavors ?? []) if (isObject(f.options_schema)) schemas.set(f.flavor, f.options_schema);
  }
  const out = [];
  for (const t of doc.block_types) {
    if (!t || typeof t.flavor !== "string" || !t.flavor || t.flavor === SHELL) continue;
    const schema = schemas.get(t.flavor) ?? (isObject(t.options_schema) ? t.options_schema : null);
    const options = {};
    const needs = [];
    for (const name of Array.isArray(schema?.required) ? schema.required : []) {
      const fallback = schema.properties?.[name]?.default;
      if (fallback === undefined) needs.push(String(name));
      else options[name] = fallback;
    }
    const state = String(t.state ?? "available");
    out.push({
      flavor: t.flavor,
      title: typeof t.title === "string" && t.title.trim() && t.title !== t.flavor ? t.title.trim() : named(t.flavor),
      about: typeof t.description === "string" ? t.description : "",
      plugin: typeof t.plugin === "string" ? t.plugin : "",
      reason: state === "available" ? null : state.replace(/^unavailable:\s*/, ""),
      options,
      needs,
    });
  }
  return out;
}

export const shortReason = (block) => (block.reason ? UNAVAILABLE[block.reason]?.[0] ?? "Unavailable" : "");

// the toast for a block that cannot be opened from the window, or null
export function refusal(block) {
  // the toast shows two lines and copies its whole body, so a command goes there alone
  if (block.reason === "plugin_failed" && block.plugin) {
    return { title: `${block.title} kept crashing and was stopped`, body: `dactyl api call server.plugin_restart ${quoted(JSON.stringify({ name: block.plugin }))}` };
  }
  if (block.reason) return { title: `${block.title} is unavailable`, body: UNAVAILABLE[block.reason]?.[1] ?? "It cannot be opened right now." };
  if (block.needs.length) {
    const example = JSON.stringify({ ...block.options, ...Object.fromEntries(block.needs.map((n) => [n, "..."])) });
    return { title: `${block.title} needs options to open`, body: `dactyl block new ${block.flavor} ${quoted(example)}` };
  }
  return null;
}

const ROWS = 5;

// a menu's Blocks group: nothing when there are none, and a way to the rest when there are many
export function blockRows(list) {
  const shown = list.length > ROWS ? list.slice(0, ROWS - 1) : list;
  const rows = shown.map((block, i) => ({ block, label: block.title, note: shortReason(block), head: i === 0 ? "Blocks" : "" }));
  if (shown.length < list.length) rows.push({ block: null, label: "More blocks...", note: String(list.length - shown.length), head: "" });
  return rows;
}

export function blockArgs(block, terminal) {
  const options = Object.keys(block.options).length ? [JSON.stringify(block.options)] : [];
  return ["block", "new", block.flavor, ...options, "--block", terminal, "--json"];
}

// the pane a new block goes beside: the one asked for, else the shown tab's focused terminal
export function anchorFor(panes, spaces, wanted) {
  const asked = panes.find((p) => p.pane === wanted);
  const space = spaces.find((s) => (asked ? s.tabs?.some((t) => t.id === asked.tab) : s.active)) ?? null;
  const tab = asked?.tab ?? space?.tabs?.find((t) => t.active)?.id;
  const mine = panes.filter((p) => p.tab === tab && p.terminal);
  return { space, pane: mine.find((p) => p.pane === wanted) ?? mine.find((p) => p.focused) ?? mine[0] ?? null };
}
