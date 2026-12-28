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

export const lastLine = (r) => (r.stderr || r.stdout).trim().split("\n").pop().replace(/^(rex|Error): /, "");
