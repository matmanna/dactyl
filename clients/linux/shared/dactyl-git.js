// every git call the window makes, run in a session's folder
import { exec } from "herdr";
import { onWindows, kindOf } from "./dactyl-host.js";
import { windowsPath, joinPath } from "./dactyl-paths.js";

// a folder's own config can name a program for git to ask about changes, and a status would write the index and run its hooks
const OPTIONS = ["-c", "core.fsmonitor=false", "--no-optional-locks", "--no-pager"];
// in a partial clone even a read can fetch, and older git knows only the second name
const OFFLINE = ["GIT_NO_LAZY_FETCH=1", "GIT_ALLOW_PROTOCOL="];

export async function git(args, { fetch = false, ...options } = {}) {
  if (!onWindows(options.on)) return exec("env", [...(fetch ? [] : OFFLINE), "git", ...OPTIONS, ...args], options);
  let done;
  try {
    done = await exec("git", [...(fetch ? [] : ["--no-lazy-fetch"]), ...OPTIONS, ...args], options);
  } catch (e) {
    throw /program not found/i.test(e?.message ?? e) ? new Error("Git is not installed") : e;
  }
  // from 2.45. an older one stops at the option it does not know, so it cannot fetch either
  if (done.code === 129 && /no-lazy-fetch/.test(done.stderr)) throw new Error("This needs git 2.45 or newer");
  return done;
}

// a submodule has its own config, so only its commit is compared
export const STATUS = ["status", "--porcelain", "--ignore-submodules=dirty"];

// an include with a condition can read differently in a new worktree, so it counts as a program
const READS = /^(filter\..*\.(clean|process)|lfs\.extension\..*|includeif\..*)$/i;
const CHECKS_OUT = /^(filter\..*\.(clean|smudge|process)|lfs\.(extension|customtransfer)\..*|includeif\..*|core\.hookspath|hook\..*\.command)$/i;
const FETCHES = /^(core\.(sshcommand|gitproxy|askpass)|credential\.(.*\.)?helper|remote\..*\.(uploadpack|vcs)|protocol\..*|gc\.recentobjectshook)$/i;
const MAY_FETCH = /^(extensions\.partialclone|remote\..*\.promisor|filter\..*\.(smudge|process))$/i;
const HELPER_URL = /^(remote\..*\.url\n|url\.)[\w-]+::/i;

// git config --list --show-scope -z: the keys a repository sets that name a program, unless the user's own config says the same
export function ownPrograms(text, checkout = false) {
  const parts = String(text ?? "").split("\0");
  const set = [];
  for (let i = 0; i + 1 < parts.length; i += 2) set.push({ mine: /^(global|system|command)$/.test(parts[i]), line: parts[i + 1], key: parts[i + 1].split("\n")[0] });
  const mine = new Set(set.filter((s) => s.mine).map((s) => s.line));
  const fetches = checkout && set.some((s) => MAY_FETCH.test(s.key));
  const runs = (s) => (checkout ? CHECKS_OUT : READS).test(s.key) || (fetches && (FETCHES.test(s.key) || HELPER_URL.test(s.line)));
  return [...new Set(set.filter((s) => !s.mine && !mine.has(s.line) && runs(s)).map((s) => s.key))];
}

const UNKNOWN = ["programs"];
const listed = async (options, checkout) => {
  const r = await git(["config", "--list", "--show-scope", "--includes", "-z"], options).catch(() => null);
  return r?.code === 0 ? ownPrograms(r.stdout, checkout) : UNKNOWN;
};

// what reading a worktree's changes would run
export const readPrograms = (options) => listed(options, false);

const HOOKS = 'cd -- "$1" 2>/dev/null || exit 0; shift; for h; do [ ! -x "$h" ] || echo "$h"; done';

// git for windows runs a hook that is there, and also looks for it as a program. one that cannot be read counts
async function hooksOnWindows(folder, hooks) {
  const there = await Promise.all(hooks.map(async (h) => (await kindOf(joinPath(folder, h))) ?? (await kindOf(joinPath(folder, `${h}.exe`)))));
  return hooks.filter((_h, i) => there[i]);
}

async function withHooks(named, hooks, options) {
  const [dir, common] = await Promise.all([["--git-path", "hooks"], ["--git-common-dir"]].map((a) => git(["rev-parse", ...a], options)));
  if (dir.code !== 0 || common.code !== 0) return UNKNOWN;
  const at = dir.stdout.replace(/\n$/, "");
  if (at !== `${common.stdout.replace(/\n$/, "")}/hooks`) return named;
  if (onWindows(options.on)) return [...named, ...(await hooksOnWindows(windowsPath(at) || at.startsWith("/") ? at : joinPath(options.cwd, at), hooks))];
  const found = await exec("sh", ["-c", HOOKS, "sh", at, ...hooks], options);
  return [...named, ...(found.code === 0 ? found.stdout.split("\n").filter(Boolean) : UNKNOWN)];
}

// what making a worktree would run, with the hooks in the repository's own folder
export const checkoutPrograms = async (options) => withHooks(await listed(options, true), ["post-checkout", "post-index-change", "reference-transaction"], options);

// what renaming or deleting a branch would run
export const branchPrograms = async (options) => {
  const named = (await listed(options, true)).filter((k) => /^(core\.hookspath|hook\..*\.command|programs)$/i.test(k));
  return withHooks(named, ["reference-transaction"], options);
};
