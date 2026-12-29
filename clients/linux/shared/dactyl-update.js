// Dactyl's own updates: the app's updater is off, because it would fetch Herdr's build.
import { appHome, readTextFile, exec, notify, shared, setShared, updates, checking } from "herdr";
import { parseInfo, startedWith } from "./dactyl-system.js";

export const STATE = "dactyl.update";
const FIRST_CHECK_MS = 30000;
const DAY_MS = 86400000;
const UPDATE_MS = 600000;

async function updater(...flags) {
  const script = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  if (!script) return null;
  return exec("python3", ["-I", script, ...flags], { timeout: flags.length ? 90000 : UPDATE_MS });
}

const reason = (r) => (r.stderr || r.stdout).trim().split("\n").pop() || "The updater failed";

// null when this window does not run from an installed release
async function read(flag) {
  const r = await updater(flag, "--json");
  if (r && r.code !== 0) throw new Error(reason(r));
  return parseInfo(r?.stdout);
}

export const checkUpdate = () => read("--check");

export const installedVersion = async () => (await read("--installed"))?.installed ?? null;

// a mod is not told the window's process id, so ask a child for its parent. unknown counts as another window
export async function windowPid() {
  try { return (await exec("sh", ["-c", "echo $PPID"], { timeout: 5000 })).stdout.trim() || null; } catch { return null; }
}

async function sayInstalled() {
  const info = await read("--installed");
  if (!info) return null;
  const { state, changed } = startedWith(shared(STATE), await windowPid(), info.installed);
  if (changed) {
    state.finished = info.installed;
    notify({ title: `Dactyl ${info.installed} is installed`, body: "Close and reopen the window to use it", level: "success", timeout: 12000 });
  }
  setShared(STATE, { ...state });
  return info;
}

export async function installUpdate() {
  const r = await updater();
  if (!r) throw new Error("Dactyl's updater was not found");
  if (r.code !== 0) throw new Error(reason(r));
  await sayInstalled();
}

export function watchUpdates(cx) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    try {
      if (!(await sayInstalled())) return;
    } catch {
      return;
    }
    await cx.sleep(FIRST_CHECK_MS);
    for (;;) {
      try {
        const info = updates()?.mode === "off" ? null : await checkUpdate();
        const state = shared(STATE);
        if (info?.available && state?.told !== info.latest && state?.finished !== info.latest) {
          setShared(STATE, { ...state, told: info.latest });
          notify({ title: `Dactyl ${info.latest} is available`, body: "Click to update", timeout: 12000, action: { name: "dactyl-topbar.install_update" } });
        }
      } catch {}
      await cx.sleep(DAY_MS);
    }
  });
}
