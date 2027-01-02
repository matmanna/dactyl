// asks the person's worktrunk (https://worktrunk.dev) where a branch's worktree goes. it evaluates a template and makes nothing
import { exec } from "herdr";
import { worktrunkTemplate } from "./dactyl-worktrees.js";
import { git } from "./dactyl-git.js";
import { isAbsolute, samePath } from "./dactyl-paths.js";

const LIMIT = 8000;

// a window started from the desktop has a shorter PATH than a terminal, so the login shell's and the usual folders are tried too.
// a relative hit is dropped: it would run a program of the repository
const FIND = `w=$(command -v wt)
case $w in /*) ;; *)
  p=$("\${SHELL:-/bin/sh}" -lc 'printf "\\n%s" "$PATH"' </dev/null 2>/dev/null)
  w=$(PATH=\${p##*"
"} command -v wt) ;;
esac
case $w in /*) ;; *)
  w=
  for f in "$HOME/.cargo/bin/wt" /opt/homebrew/bin/wt /usr/local/bin/wt /home/linuxbrew/.linuxbrew/bin/wt "$HOME/.local/bin/wt" "$HOME/.nix-profile/bin/wt"; do
    if [ -x "$f" ]; then w=$f; break; fi
  done ;;
esac
`;

// the git that worktrunk runs here gets the same guards as Dactyl's own, see dactyl-git.js
const EVAL = `[ -n "$w" ] || exit 127
export GIT_OPTIONAL_LOCKS=0 GIT_NO_LAZY_FETCH=1 GIT_ALLOW_PROTOCOL= GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.fsmonitor GIT_CONFIG_VALUE_0=false
PATH="$PATH:\${w%/*}" exec "$w" step eval --format json "$1"`;

export async function hasWorktrunk(on) {
  const r = await exec("sh", ["-c", `${FIND}[ -n "$w" ]`, "sh"], { on, timeout: LIMIT }).catch(() => null);
  return r?.code === 0;
}

// worktrunk marks the error with a cross, and can warn first in words that read as if it went on
function why(text) {
  const lines = String(text ?? "").replace(/\x1b\[[0-9;]*m/g, "").split("\n").map((l) => l.trim()).filter(Boolean);
  const at = Math.max(0, lines.findIndex((l) => l.startsWith("\u2717")));
  const line = lines[at]?.replace(/^[^\w(]+/, "").replace(/^Failed to expand eval: (invalid operation: )?/, "");
  return line === "Failed to load config" && lines[at + 1] ? `${line}: ${lines[at + 1]}` : line;
}

// worktrunk writes the default branch it worked out into the repository's config. kept from reaching the remote, it can
// guess that wrong, and would go on believing it, so what was not there before is taken out again
async function leftAsFound({ cwd, on }, ask) {
  const at = { cwd, on, timeout: LIMIT };
  const key = ["config", "--local"];
  const absent = (await git([...key, "--get", "worktrunk.default-branch"], at)).code === 1;
  try {
    return await ask();
  } finally {
    if (absent) await git([...key, "--unset", "worktrunk.default-branch"], at);
  }
}

export async function worktrunkPath(branch, { cwd, on, main }) {
  const template = worktrunkTemplate(branch);
  if (!template) throw new Error("Worktrunk cannot be asked about a name with quotes, braces or backslashes");
  let r;
  try {
    r = await leftAsFound({ cwd, on }, () => exec("sh", ["-c", FIND + EVAL, "sh", template], { cwd, on, timeout: LIMIT }));
  } catch (e) {
    const said = String(e?.message ?? e);
    throw new Error(/took longer than/.test(said) ? `Worktrunk did not answer within ${LIMIT / 1000} seconds` : `Worktrunk could not be asked: ${said}`);
  }
  if (r.code === 127) throw new Error(`Worktrunk (wt) was not found${on ? ` on ${on}` : ""}`);
  if (r.code !== 0) throw new Error(`Worktrunk: ${why(r.stderr) ?? `it failed with code ${r.code}`}`);
  let path;
  try { path = JSON.parse(r.stdout).result; } catch {}
  if (typeof path !== "string" || !isAbsolute(path, false) || /[\x00-\x1f]/.test(path)) {
    throw new Error(`Worktrunk did not give a full path${path ? `: ${path}` : ""}`);
  }
  // it answers that for the default branch, whatever its template says
  if (main && samePath(path, main)) throw new Error(`Worktrunk keeps ${branch} in the repository's own folder`);
  return path;
}
