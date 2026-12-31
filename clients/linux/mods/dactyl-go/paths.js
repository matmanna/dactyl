export function uniq(list) {
  return [...new Set(list.filter(Boolean))];
}

export function order(query, entries, score, limit = 200) {
  const q = String(query ?? "").toLowerCase().trim().replace(/\s+/g, " ");
  if (!q) return entries.slice(0, limit).map((e) => ({ e, hits: [] }));
  const out = [];
  entries.forEach((e, i) => {
    const s = score(q, e);
    if (s) out.push({ e, hits: s.hits, score: s.score, i });
  });
  return out.sort((a, b) => b.score - a.score || a.i - b.i).slice(0, limit);
}
