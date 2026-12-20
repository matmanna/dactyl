export function toggle(map, id) {
  const next = { ...(map ?? {}) };
  if (next[id]) delete next[id];
  else next[id] = { armed: false };
  return next;
}

// a flag survives until its tab is shown again after having been away
export function settle(map, spaceList) {
  const flags = map ?? {};
  const seen = new Map();
  for (const s of spaceList ?? []) for (const t of s.tabs ?? []) seen.set(t.id, Boolean(s.active && t.active));
  let changed = false;
  const next = {};
  for (const [id, f] of Object.entries(flags)) {
    if (!seen.has(id)) { changed = true; continue; }
    const shown = seen.get(id);
    if (shown && f.armed) { changed = true; continue; }
    if (!shown && !f.armed) { changed = true; next[id] = { armed: true }; continue; }
    next[id] = f;
  }
  return changed ? next : flags;
}

export function markState(state, flagged) {
  return flagged && (!state || state === "idle") ? "done" : state;
}
