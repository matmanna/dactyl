// runs the installed dactyl command
import { exec, appHome, home, readTextFile, writeTextFile } from "herdr";

// exec has no standard input, and a command line can be read by other users of this computer
export async function withInput(text, use) {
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

// a slide is over in less. this is for a window that is gone before it can end the hold
const HOLD_MS = 600;
// the window asks for its last size a frame or two after the last step, on a busy computer about as late as the core answers
const LAST_MS = [30, 200];
const ANSWER_MS = 200;
// how long a core that did not answer is left alone, so that no press waits for it
const REST_MS = 5000;
const findCore = () => corePath().catch(() => null);
let core = null;
let took = 0;
let restUntil = 0;
// the latest hold that waits or stands
let newest = 0;
// a hold may stand that nobody will end
let owed = false;
let asked = Promise.resolve();
// one at a time, as a later hold replaces the time that is left
const inTurn = (work) => asked = asked.then(work);

async function hold(ms) {
  const from = Date.now();
  let code = null;
  try {
    code = (await exec(await (core ??= findCore()), ["hold-size", "--ms", String(ms)], { timeout: ANSWER_MS })).code;
  } catch {}
  const time = Date.now() - from;
  if (code === 0) {
    if (ms === HOLD_MS) took = time;
    owed = false;
    return true;
  }
  core = findCore();
  if (time >= ANSWER_MS) restUntil = Date.now() + REST_MS;
  // it may have been heard all the same
  if (code === null) owed = ms === HOLD_MS;
  return false;
}

const end = () => hold(Math.min(Math.max(took, LAST_MS[0]), LAST_MS[1]));

// programs keep their size until letSizes(), then get the last one. the hold's number, or 0 with a core that cannot do this
export async function holdSizes() {
  if (Date.now() < restUntil) return 0;
  const mine = newest = Math.max(newest + 1, Date.now());
  return inTurn(async () => {
    if (Date.now() >= restUntil && await hold(HOLD_MS)) return mine;
    if (newest === mine) {
      newest = 0;
      if (owed) inTurn(end);
    }
    return 0;
  });
}

// a newer hold is ended by its own slide
export const letSizes = (held) => inTurn(() => (newest > held ? void (owed = true) : end()));

// for the command to ask that core instead of its own
export const withCore = (core) => (command, args) => ["env", [`REX_DCORE=${core}`, command, ...args]];

export const lastLine = (r) => (r.stderr || r.stdout).trim().split("\n").pop().replace(/^(dactyl-rex|rex|Error): /, "");
