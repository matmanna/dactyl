// the options step of a block, from its json schema to the object `dactyl block new` takes

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const PATHS = ["path", "file-path", "directory", "directory-path"];
// the list is kept in the window's shared state, which turns a missing default into null
const missing = (v) => v === undefined || v === null;
const words = (name) => name.replace(/[_-]+/g, " ").replace(/^./, (c) => c.toUpperCase());

function kindOf(p) {
  if (Array.isArray(p.enum) && p.enum.length) return "choice";
  const type = Array.isArray(p.type) ? p.type.find((t) => t !== "null") : p.type;
  if (type === "boolean" || type === "integer" || type === "number") return type;
  if (type === "string") return PATHS.includes(p.format) ? "path" : "text";
  return "json";
}

// required ones first, in the schema's order: the rest arrive sorted by name
export function fieldsOf(schema) {
  const props = isObject(schema?.properties) ? schema.properties : {};
  const required = Array.isArray(schema?.required) ? schema.required.map(String) : [];
  const names = [...required, ...Object.keys(props).filter((n) => !required.includes(n)).sort()];
  return names.map((name) => {
    const p = isObject(props[name]) ? props[name] : {};
    const kind = kindOf(p);
    return {
      name, kind,
      label: typeof p.title === "string" && p.title.trim() ? p.title.trim() : words(name),
      about: typeof p.description === "string" ? p.description : "",
      required: required.includes(name),
      choices: kind === "choice" ? p.enum : [],
      names: Array.isArray(p.enumNames) ? p.enumNames.map(String) : [],
      when: isObject(p.show_when) ? p.show_when : null,
      fallback: p.default,
      min: typeof p.minimum === "number" ? p.minimum : null,
      max: typeof p.maximum === "number" ? p.maximum : null,
      type: Array.isArray(p.type) ? p.type[0] : p.type,
    };
  });
}

export const choiceName = (f, n) => f.names?.[n] ?? (typeof f.choices[n] === "string" ? f.choices[n] : JSON.stringify(f.choices[n]));

const asText = (f, v) => (missing(v) ? "" : f.kind === "json" && typeof v !== "string" ? JSON.stringify(v) : String(v));

// text for a field that is typed, a boolean for a switch, an index or -1 for a choice
export function initialValues(fields) {
  const out = {};
  for (const f of fields) {
    if (f.kind === "boolean") out[f.name] = missing(f.fallback) ? null : Boolean(f.fallback);
    else if (f.kind === "choice") out[f.name] = f.choices.findIndex((c) => JSON.stringify(c) === JSON.stringify(f.fallback));
    else out[f.name] = asText(f, f.fallback);
  }
  return out;
}

export function fullPath(text, home, cwd) {
  if (text === "~") return home || text;
  if (text.startsWith("~/")) return home ? home + text.slice(1) : text;
  if (text.startsWith("/") || !cwd) return text;
  return `${cwd.replace(/\/$/, "")}/${text.replace(/^\.\//, "")}`;
}

function read(f, raw, where) {
  if (f.kind === "path") return { value: fullPath(raw, where.home, where.cwd) };
  if (f.kind === "integer" || f.kind === "number") {
    const n = Number(raw.trim());
    if (!raw.trim() || !Number.isFinite(n) || (f.kind === "integer" && !Number.isInteger(n))) return { error: f.kind === "integer" ? "Not a whole number" : "Not a number" };
    if (f.min !== null && n < f.min) return { error: `${f.min} or more` };
    if (f.max !== null && n > f.max) return { error: `${f.max} or less` };
    return { value: n };
  }
  if (f.kind === "json") {
    try {
      const value = JSON.parse(raw);
      if (f.type === "array" && !Array.isArray(value)) return { error: "Not a JSON list" };
      if (f.type === "object" && !isObject(value)) return { error: "Not a JSON object" };
      return { value };
    } catch {
      return f.type ? { error: f.type === "array" ? "Not a JSON list" : "Not a JSON object" } : { value: raw };
    }
  }
  return { value: raw };
}

// empty: the required ones without a value. ready when every required field has a value and no typed one is wrong
export function checkValues(fields, values, where = {}) {
  const options = {};
  const errors = {};
  const empty = [];
  for (const f of fields) {
    const v = values[f.name];
    if (f.kind === "boolean") {
      if (v !== null || f.required) options[f.name] = Boolean(v);
    } else if (f.kind === "choice") {
      if (v >= 0) options[f.name] = f.choices[v];
      else if (f.required) empty.push(f.name);
    } else if (v === undefined || v === "") {
      if (f.required) empty.push(f.name);
    } else {
      const got = read(f, v, where);
      if (got.error) errors[f.name] = got.error;
      else options[f.name] = got.value;
    }
  }
  return { options, errors, empty, ready: !empty.length && !Object.keys(errors).length };
}
