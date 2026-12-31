const MARK = { error: "failed", warning: "warning", success: "done" };

// what a toast says: a title, then for an agent what happened and in which project, then a message.
// agent is { name, project, state, word, message } for one that waits, failed or finished
export function noticeOf({ title, body, level, action }, agent) {
  const login = /^([a-z0-9][a-z0-9_.-]{0,31}) needs login; run hc machine login \1$/.exec(body ?? "");
  if (login) return { title: `${login[1]} needs a login`, body: `hc machine login ${login[1]}`, mark: "blocked", copy: `hc machine login ${login[1]}` };
  if (agent) return { title: agent.name, state: agent.word, project: agent.project === agent.name ? "" : agent.project, body: agent.message, mark: agent.state, copy: null };
  return { title: title ?? "Dactyl", body: body ?? "", mark: MARK[level] ?? null, copy: level === "error" && !action && body ? body : null };
}

// herdr-app's own agent notices are the ones that lead to agent.focus
export function kindOf({ level, action }, report) {
  if (action?.name !== "agent.focus") return null;
  if (report?.state === "done") return "done";
  if (report?.state === "blocked" || report?.state === "error") return "needs";
  return level === "info" ? "done" : "needs";
}

// only an agent's notice can be turned off, by what happened or by where it would show
export function wanted(prefs, kind, away) {
  if (!kind) return true;
  return prefs?.[kind] !== false && prefs?.[away ? "desktop" : "window"] !== false;
}

const SHOWN = 3;

// which notices on screen make room for the last of the list, oldest first: { terminal, keep } each,
// where keep is for one that waits for the person or tells of an error
export function makesRoom(shown) {
  const next = shown.at(-1);
  const others = shown.slice(0, -1);
  const out = others.filter((n) => n.terminal && n.terminal === next.terminal);
  const left = others.filter((n) => !out.includes(n));
  while (left.length >= SHOWN) out.push(...left.splice(Math.max(0, left.findIndex((n) => !n.keep)), 1));
  return out;
}
