// what the Agents and Server sections say, apart from how it draws it

export const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function uptime(ms) {
  const m = Math.floor((ms ?? 0) / 60000);
  if (m < 1) return "less than a minute";
  if (m < 60) return count(m, "minute");
  const h = Math.floor(m / 60);
  if (h < 48) return m % 60 ? `${count(h, "hour")} ${count(m % 60, "minute")}` : count(h, "hour");
  return `${count(Math.floor(h / 24), "day")} ${count(h % 24, "hour")}`;
}

export function stopText(sessions, programs) {
  return `This ends ${count(programs, "running program")} in ${count(sessions, "session")} on this computer. This window then starts the server again: sessions stay, with a new shell where each program was. Programs set to be kept are started again.`;
}

const word = (s) => (/^[\w:.+-]{1,40}$/.test(s ?? "") ? s : "unknown");
const LAYOUTS = ["dactyl", "dactyl-glass", "dactyl-frost"];

export function versionText({ dactyl, app, server }) {
  return [`Dactyl ${dactyl || "from source"}`, `herdr-app ${app || "unknown"}`, server ? `${server.name} ${server.version}` : "server not running"].join("\n");
}

// fixed words, versions and counts only: no names, paths, addresses or log lines
export function debugText({ system, desktop, session, layout, sessions, programs, machines, errors, ...versions }) {
  return [
    versionText(versions),
    `system ${/^[\w.+ -]{1,60}$/.test(system ?? "") ? system : "unknown"}`,
    `desktop ${word(desktop)}, ${word(session)}`,
    `layout ${LAYOUTS.includes(layout) ? layout : "other"}`,
    `${count(sessions, "session")}, ${count(programs, "running program")}, ${count(machines, "other machine")}`,
    count(errors, "window error"),
  ].join("\n");
}

// the server choice stays, and usage data from the window app stays off
export function resetSettings(person) {
  const kept = { telemetry: false };
  for (const key of ["core", "wsl"]) if (person?.[key] !== undefined) kept[key] = person[key];
  return kept;
}

export function hookText(name, agent, share, on) {
  const what = `${count(agent.events.length, "hook")} (${agent.events.join(", ")})`;
  return on
    ? `This adds ${what} to ${agent.file} that run ${share}/${agent.script}. A copy of the file is kept beside it.`
    : `This removes Dactyl's ${what} for ${name} from ${agent.file}. Hooks you added or changed stay.`;
}
