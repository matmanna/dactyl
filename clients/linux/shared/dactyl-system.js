import { windowsPath } from "./dactyl-paths.js";

export const PROBE = 'printf "niri=%s hypr=%s sway=%s wmctrl=%s" "${NIRI_SOCKET:+1}" "${HYPRLAND_INSTANCE_SIGNATURE:+1}" "${SWAYSOCK:+1}" "$(command -v wmctrl)"';

export function parseProbe(text) {
  const get = (k) => new RegExp(`${k}=(\\S*)`).exec(text ?? "")?.[1] ?? "";
  return { niri: get("niri") === "1", hypr: get("hypr") === "1", sway: get("sway") === "1", wmctrl: Boolean(get("wmctrl")) };
}

export function fullscreenPlan(have) {
  if (have.niri) return { cmd: "niri", args: ["msg", "action", "fullscreen-window"] };
  if (have.hypr) return { cmd: "hyprctl", args: ["dispatch", "fullscreen"] };
  if (have.sway) return { cmd: "swaymsg", args: ["fullscreen", "toggle"] };
  if (have.wmctrl) return { cmd: "wmctrl", args: ["-r", ":ACTIVE:", "-b", "toggle,fullscreen"] };
  return null;
}

export function readyToUpdate(agentList) {
  return !(agentList ?? []).some((a) => a.status === "working");
}

export function parseInfo(text) {
  try {
    const d = JSON.parse(text);
    return d && typeof d === "object" && d.kind === "release" ? d : null;
  } catch {
    return null;
  }
}

// what this window should say, given what is stored and which version is on disk
export function startedWith(stored, pid, installed) {
  if (!pid || stored?.pid !== pid) return { state: { pid, started: installed, told: stored?.told ?? null }, changed: false };
  return { state: stored, changed: stored.started !== installed && stored.finished !== installed };
}

const LOG_LINES = 200;

// what to run for the window's status, its version and the end of its log. windows has no env or tail, and the window app is not on PATH there
export function questions(userHome, appHome) {
  const log = `${appHome}/app.log`;
  if (!windowsPath(userHome)) {
    return { status: ["env", [`HERDR_APP_HOME=${appHome}`, "herdr-app", "status"]], version: ["herdr-app", ["--version"]], log: ["tail", ["-n", String(LOG_LINES), log]] };
  }
  // a program started here gets the window's own environment, HERDR_APP_HOME with it
  const app = (what) => ["powershell", ["-NoProfile", "-Command", `& ($env:LOCALAPPDATA + '\\Programs\\dactyl\\app\\herdr-app.exe') ${what}`]];
  // powershell ends a quoted text at a curly quote too
  const quoted = `'${log.replace(/['\u2018-\u201b]/g, "$&$&")}'`;
  const read = `[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Content -Tail ${LOG_LINES} -Encoding UTF8 -LiteralPath ${quoted}`;
  return { status: app("status"), version: app("--version"), log: ["powershell", ["-NoProfile", "-Command", read]] };
}
