// what the window asks of the desktop
import { exec, window, appHome } from "herdr";
import { onWindows, kindOf } from "./dactyl-host.js";
import { native, windowsPath } from "./dactyl-paths.js";

export const onMac = () => window()?.platform === "macos";

// where plugins.py and the lua blocks keep their files, as hostos.py picks it
const RUNTIME = 'd=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}; [ -n "${XDG_RUNTIME_DIR:-}" ] || [ -d "$d" ] || d=${XDG_STATE_HOME:-$HOME/.local/state}/dactyl/run; printf %s "$d"';
export const runtimeDir = async () => (await exec("sh", ["-c", RUNTIME], { timeout: 5000 })).stdout;

// macos runs a program or an app that is opened, so those are shown in the finder instead
export const MAC_OPEN = `
case "$1" in
  *://* | mailto:*) exec open "$1" ;;
  *.app | *.app/ | *.command | *.tool | *.terminal | *.workflow | *.action | *.pkg | *.mpkg | *.jar | *.scpt | *.applescript | *.fileloc | *.inetloc | *.webloc) exec open -R "$1" ;;
esac
if [ -f "$1" ] && [ -x "$1" ]; then exec open -R "$1"; fi
exec open "$1"
`;

const pathOf = (target) => {
  const m = /^file:\/\/(?:localhost)?(\/.*)$/i.exec(target);
  if (!m) return target;
  try { return decodeURIComponent(m[1]); } catch { return m[1]; }
};

// the path is the argument after these, written as in a url: every name windows allows is then one plain word to powershell.
// a powershell 7 above the window leaves its modules in PSModulePath, and this older one cannot load those
const asked = (then) => `& { param($word)
$ErrorActionPreference = 'Stop'
$env:PSModulePath = $PSHOME + '\\Modules'
$path = [Uri]::UnescapeDataString($word)
${then} }`;
// the \ at the end lets windows take it for a folder only, never for a program
const OPEN_FOLDER = asked("[Diagnostics.Process]::Start($path.TrimEnd('\\') + '\\') | Out-Null");
// explorer /select, opens the folder and selects nothing when it did not have that folder open before
const SELECT_FILE = asked(`Add-Type 'using System; using System.Runtime.InteropServices;
public static class Shown {
  [DllImport("ole32.dll")] static extern int CoInitializeEx(IntPtr none, uint how);
  [DllImport("ole32.dll")] static extern void CoUninitialize();
  [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern IntPtr ILCreateFromPathW(string path);
  [DllImport("shell32.dll")] static extern void ILFree(IntPtr item);
  [DllImport("shell32.dll")] static extern int SHOpenFolderAndSelectItems(IntPtr item, uint count, IntPtr items, uint flags);
  public static bool InFolder(string path) {
    int com = CoInitializeEx(IntPtr.Zero, 2);
    IntPtr item = ILCreateFromPathW(path);
    try { return item != IntPtr.Zero && SHOpenFolderAndSelectItems(item, 0, IntPtr.Zero, 0) == 0; }
    finally { if (item != IntPtr.Zero) ILFree(item); if (com >= 0) CoUninitialize(); }
  }
}'
if (-not [Shown]::InFolder($path)) { exit 1 }`);
const asWord = (path) => encodeURIComponent(path).replace(/[!'()*~]/g, (c) => `%${c.charCodeAt(0).toString(16)}`);

// windows runs a program or a script that is opened, so a file is shown in its folder instead
async function openOnWindows(target) {
  if (/^(https?|mailto):/i.test(target)) return exec("rundll32", ["url.dll,FileProtocolHandler", target]);
  const path = native(pathOf(target).replace(/^\/(?=[A-Za-z]:)/, ""));
  if (!windowsPath(path)) throw new Error(`Cannot open ${target}`);
  const folder = (await kindOf(path)) === "folder";
  const r = await exec("powershell", ["-NoProfile", "-NonInteractive", "-Command", folder ? OPEN_FOLDER : SELECT_FILE, asWord(path)], { timeout: 15000 }).catch(() => null);
  if (r?.code === 0) return r;
  return exec("explorer", [folder ? path : path.replace(/[^\\]*$/, "").replace(/([^:])\\$/, "$1")]);
}

// a link, a file or a folder, with the program the person uses for it
export const openOutside = (target) => (onWindows() ? openOnWindows(target) : onMac() ? exec("sh", ["-c", MAC_OPEN, "sh", pathOf(target)]) : exec("xdg-open", [target]));

const URGENCY = { error: "critical", warning: "normal", success: "low", info: "low" };
// notification bodies may hold markup on linux: a link or an image url in a terminal's text must stay text
const plain = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function noticeArgs({ title, body = "", level }) {
  const urgency = level === undefined ? [] : [`--urgency=${URGENCY[level] ?? "normal"}`];
  return ["--app-name=Dactyl", `--icon=${appHome()}/dactyl/icons/app.png`, ...urgency, "--", title, plain(body)];
}

// on macos through Dactyl's own app when it is there. to is the terminal a click goes to
const macNotice = ({ title, body = "" }, to = "", wait = []) =>
  exec("sh", [`${appHome()}/mods/dactyl-toast/notify-mac.sh`, ...wait, to, to, title, body], wait.length ? { timeout: 60000 } : undefined);
export const notifyOutside = (notice, to) => (onMac() ? macNotice(notice, to) : exec("notify-send", noticeArgs(notice)));
// returns once it was shown, and throws when it was not. on macos the first one waits for the person's answer
export async function testOutside(notice) {
  const r = await (onMac() ? macNotice(notice, "", ["--wait"]) : notifyOutside(notice));
  if (onMac() && r.code === 3) throw new Error("Turn Dactyl on in System Settings, under Notifications");
  if (r.code !== 0) throw new Error(r.stderr.trim());
}
export const canNotifyOutside = () => (onMac() ? Promise.resolve(true)
  : exec("notify-send", ["--version"], { timeout: 5000 }).then((r) => r.code === 0, () => false));
