// the Blocks section: every block type, and the settings of one, from the schema `dactyl block settings` gives
import { notify } from "herdr";
import { blocks } from "./dactyl-blockopen.js";
import { fieldsOf, choiceName } from "./dactyl-blockform.js";
import { dactyl } from "./dactyl-command.js";

const BUTTONS = 3;
const BROWSER = "dev.dactyl.browser";

async function settingsOf(flavor, ...change) {
  const r = await dactyl(["block", "settings", flavor, ...change, "--json"], { timeout: 20000 });
  if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim().split("\n").pop().replace(/^(rex|Error): /, ""));
  const { schema, values } = JSON.parse(r.stdout);
  return { fields: fieldsOf(schema), values };
}

export const showBlock = (screen, cx, b) => cx.spawn(async (cx) => {
  try {
    const found = await settingsOf(b.flavor);
    if (!screen.pick && !screen.block && (screen.section === "blocks" || screen.query)) screen.openBlock(cx, { flavor: b.flavor, title: b.title, about: b.about, ...found });
  } catch (e) {
    notify({ title: `Could not read the settings of ${b.title}`, body: String(e?.message ?? e), level: "error" });
  }
});

export function blockListRows(screen, add, button) {
  const own = blocks().filter((b) => !b.managed);
  const order = [...own.filter((b) => b.flavor === BROWSER), ...own.filter((b) => b.flavor !== BROWSER)];
  for (const [i, b] of order.entries()) {
    const builtin = b.flavor === BROWSER;
    const head = screen.query.trim() ? undefined : builtin ? "Built in" : i === 0 || order[i - 1].flavor === BROWSER ? "From your own files" : undefined;
    const fields = b.settings ?? [];
    const open = (cx) => showBlock(screen, cx, b);
    add("blocks", `block-${b.flavor}`, b.title, fields.length ? button("Change", open) : { type: "info" },
      { note: b.about, head, words: fields.flatMap((f) => [f.label, f.about, ...f.names]).join(" ") });
  }
}

function save(screen, cx, key, value, text) {
  const { flavor } = screen.block;
  const show = (found) => { if (screen.block?.flavor === flavor) screen.block = { ...screen.block, ...found }; };
  show({ values: { ...screen.block.values, [key]: value } });
  screen.writing = screen.writing
    .then(async () => show(await settingsOf(flavor, key, text)))
    .catch(async (e) => {
      notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
      try { show(await settingsOf(flavor)); } catch {}
    });
  screen.writing.then(() => cx.notify());
  cx.notify();
}

export function blockSettingRows(screen) {
  const { fields, values } = screen.block;
  const shown = fields.filter((f) => Object.entries(f.when ?? {}).every(([k, v]) => values[k] === v));
  return shown.map((f) => {
    const value = values[f.name] ?? undefined;
    const row = { section: screen.section, id: `block-set-${f.name}`, title: f.label, note: f.about, value };
    const set = (cx, v) => save(screen, cx, f.name, v, typeof v === "string" ? v : JSON.stringify(v));
    if (f.kind === "boolean") return { ...row, type: "switch", value: Boolean(value), set };
    if (f.kind === "choice") {
      const options = f.choices.map((c, n) => ({ value: c, label: choiceName(f, n) }));
      if (options.length <= BUTTONS) return { ...row, type: "seg", options, set };
      return { ...row, type: "pick", shown: options.find((o) => o.value === value)?.label, options, set };
    }
    const list = f.type === "array";
    const text = Array.isArray(value) ? value.join(", ") : value === undefined ? "" : String(value);
    return {
      ...row, type: "pick", value: text, text, shown: text || "None",
      message: list ? "Separate more than one with a comma" : undefined,
      typed: (q) => [{ value: q, label: q ? `Use ${q}` : "None" }],
      set: (cx, v) => save(screen, cx, f.name, list ? v.split(/[,\s]+/).filter(Boolean) : v, v),
    };
  });
}
