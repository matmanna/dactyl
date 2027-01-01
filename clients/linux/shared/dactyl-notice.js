// the action of a notice that goes when its move is done
export const MOVING = "dactyl-topbar.move_wait:";

// what a toast says and offers to copy, or the name of the only button that runs its action. agent is { where, state, line } for one that waits, failed or finished
export function noticeOf({ title, body, level, action }, agent) {
  const login = /^([a-z0-9][a-z0-9_.-]{0,31}) needs login; run hc machine login \1$/.exec(body ?? "");
  if (login) return { title: `${login[1]} needs a login`, body: `hc machine login ${login[1]}`, copy: `hc machine login ${login[1]}` };
  if (agent) return { title: agent.where, body: agent.line || (agent.state === "done" ? "Finished" : title ?? ""), copy: null };
  if (action?.name?.startsWith("dactyl-topbar.undo_move")) return { title, body: body ?? "", copy: null, act: "Undo" };
  return { title: title ?? "Dactyl", body: body ?? "", copy: level === "error" && !action && body ? body : null };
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
