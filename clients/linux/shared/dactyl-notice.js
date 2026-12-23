// what a toast says and offers to copy. agent is { where, state, line } for one that waits, failed or finished
export function noticeOf({ title, body, level, action }, agent) {
  const login = /^([a-z0-9][a-z0-9_.-]{0,31}) needs login; run hc machine login \1$/.exec(body ?? "");
  if (login) return { title: `${login[1]} needs a login`, body: `hc machine login ${login[1]}`, copy: `hc machine login ${login[1]}` };
  if (agent) return { title: agent.where, body: agent.line || (agent.state === "done" ? "Finished" : title ?? ""), copy: null };
  return { title: title ?? "Dactyl", body: body ?? "", copy: level === "error" && !action && body ? body : null };
}
