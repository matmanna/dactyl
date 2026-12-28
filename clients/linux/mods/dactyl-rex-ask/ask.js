// a question from init.lua: which rows it shows, and what choosing one answers
import { scoreEntry } from "./dactyl-match.js";

export class Ask {
  constructor(spec) {
    this.spec = spec;
    this.query = spec.value ?? "";
    this.items = (spec.items ?? []).map((item, i) => ({ item, i, title: item.title, aliases: [], where: [item.subtitle, item.detail].filter(Boolean).join(" ") }));
    this.chosen = new Set((spec.items ?? []).filter((i) => i.selected).map((i) => i.id));
  }

  get tall() {
    return this.items.some((e) => e.item.subtitle);
  }

  // { kind: "item", item, hits } or { kind: "confirm" | "text", title }
  rows() {
    const { spec, query } = this;
    if (spec.kind === "input") return [{ kind: "text", title: spec.confirm ?? `Use "${query}"` }];
    const q = query.toLowerCase().trim().replace(/\s+/g, " ");
    const found = q
      ? this.items.map((e) => ({ e, s: scoreEntry(q, e) })).filter((r) => r.s).sort((a, b) => b.s.score - a.s.score || a.e.i - b.e.i)
      : this.items.map((e) => ({ e, s: { hits: [] } }));
    const out = found.map(({ e, s }) => ({ kind: "item", item: e.item, hits: s.hits }));
    if (spec.multiple) out.push({ kind: "confirm", title: `${spec.confirm ?? "Choose"} ${this.chosen.size} selected` });
    if (spec.allow_other && query.trim()) out.push({ kind: "text", title: spec.confirm ? `${spec.confirm} "${query}"` : `Use "${query}"` });
    return out;
  }

  // the answer a row gives, or null when it only changed what is chosen
  take(row) {
    if (!row) return null;
    if (row.kind === "text") return { text: this.query };
    if (row.kind === "confirm") return this.confirm();
    if (!this.spec.multiple) return { id: row.item.id };
    if (!this.chosen.delete(row.item.id)) this.chosen.add(row.item.id);
    return null;
  }

  confirm() {
    return this.spec.multiple ? { ids: this.items.map((e) => e.item.id).filter((id) => this.chosen.has(id)) } : null;
  }
}
