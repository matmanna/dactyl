// runs the installed dactyl command
import { exec, appHome, home, readTextFile, writeTextFile } from "herdr";

// exec has no standard input, and a command line can be read by other users of this computer
async function withInput(text, use) {
  const made = await exec("sh", ["-c", 'umask 077; mktemp -d "${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}/dactyl-reply.XXXXXX"'], { timeout: 5000 });
  const folder = made.stdout.trim();
  if (made.code !== 0 || !folder) throw new Error("the text could not be handed over, so nothing was sent");
  try {
    await writeTextFile(`${folder}/text`, text, null);
    return await use((command, args) => ["sh", ["-c", 'from=$1; shift; exec "$@" < "$from"', "sh", `${folder}/text`, command, ...args]]);
  } finally {
    await exec("rm", ["-rf", folder], { timeout: 5000 }).catch(() => {});
  }
}

// text goes to the command's standard input
export const dactylWith = (text, args, options) => withInput(text, (from) => dactyl(args, options, from));

export async function dactyl(args, options, from = (command, args) => [command, args]) {
  const updater = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  const beside = updater.replace(/clients\/linux\/setup\/update\.py$/, "compat/rex-cli/dactyl");
  const ways = [...(beside && beside !== updater ? [["python3", [beside]]] : []), [`${home()}/.local/bin/dactyl`, []], ["dactyl", []]];
  let last = null;
  for (const [command, first] of ways) {
    try {
      const r = await exec(...from(command, [...first, ...args]), options);
      // sh says so when there is no such command
      if (r.code === 127) throw new Error("the dactyl command was not found");
      // python3 starts even when the script beside the updater is gone
      if (r.code === 2 && first.length && /can't open file/.test(r.stderr)) continue;
      return r;
    } catch (e) {
      last = e;
    }
  }
  throw last ?? new Error("the dactyl command was not found");
}

export async function onCore() {
  return ((await readTextFile(`${appHome()}/dactyl/core`)) ?? "").trim() !== "herdr";
}

// args: none. prints the core the app runs: the first in HERDR_CORE_DIRS, else the one on PATH
const CORE = `
IFS=:
for d in \${HERDR_CORE_DIRS:-}; do for n in herdr-core hc; do [ -x "$d/$n" ] && { echo "$d/$n"; exit 0; }; done; done
command -v hc || command -v herdr-core
`;

export async function corePath() {
  try {
    const core = JSON.parse((await readTextFile(`${appHome()}/settings.json`)) ?? "{}").core;
    if (typeof core === "string" && core) return core.startsWith("~/") ? `${home()}/${core.slice(2)}` : core;
  } catch {}
  return (await exec("sh", ["-c", CORE, "sh"], { timeout: 5000 })).stdout.trim().split("\n").pop() || "hc";
}

// a slide of the sidebar takes its last column about 200 ms after this is asked, and a busy computer is later
const HOLD_MS = "300";
let core = null;

// programs keep their size for a moment, then get the last one. false with a core that cannot do this
export async function holdSizes() {
  try {
    return (await exec(core ??= await corePath(), ["hold-size", "--ms", HOLD_MS], { timeout: 200 })).code === 0;
  } catch {
    return false;
  }
}

// for the command to ask that core instead of its own
export const withCore = (core) => (command, args) => ["env", [`REX_DCORE=${core}`, command, ...args]];

export const lastLine = (r) => (r.stderr || r.stdout).trim().split("\n").pop().replace(/^(rex|Error): /, "");
