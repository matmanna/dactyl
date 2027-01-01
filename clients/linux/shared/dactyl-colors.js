// a shell's startup files (pywal and the like) can set a terminal's colors with escape codes, and those win over
// the theme's. this clears them when the theme changes and when a new shell is ready
import { appHome, exec, hc, shared, setShared, theme, checking } from "herdr";
import { drawnTerminals } from "./dactyl-once.js";

const FOLLOW = "dactyl.colors.follow";

export const following = () => shared(FOLLOW) !== false;
export const setFollowing = (on) => setShared(FOLLOW, on);

// what to clear, given what was seen last time. a machine's terminals have a / in their address
export function plan(was, now) {
  if (!now.on) return { seen: { on: false, look: now.look, known: [] }, all: false, clear: [] };
  const known = now.addresses.filter((a) => !String(a).includes("/"));
  const all = Boolean(was) && (!was.on || was.look !== now.look);
  return { seen: { on: true, look: now.look, known }, all, clear: all ? known : known.filter((a) => !was?.known.includes(a)) };
}

async function clearColors(addresses, now) {
  const pids = await Promise.all(addresses.map(async (a) => {
    try { return JSON.parse((await hc(["get", a, "--json"])).stdout).pid; } catch { return null; }
  }));
  const args = pids.filter(Boolean).map(String);
  if (args.length) await exec("python3", ["-I", `${appHome()}/mods/dactyl-topbar/colors.py`, now ? "now" : "ready", ...args], { timeout: 30000 });
}

export class TerminalColors {
  observe(cx) {
    const t = theme();
    const next = plan(this.seen, {
      on: following(), look: [t.background, t.foreground, t.accent].map((c) => String(c).slice(0, 7)).join(" "), addresses: drawnTerminals().map((x) => x.address),
    });
    this.seen = next.seen;
    if (!next.clear.length || checking()) return;
    cx.spawn(async () => { try { await clearColors(next.clear, next.all); } catch {} });
  }
}
