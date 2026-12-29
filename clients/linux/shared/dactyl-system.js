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
