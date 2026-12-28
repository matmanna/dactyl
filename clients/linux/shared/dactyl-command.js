// runs the installed dactyl command
import { exec, appHome, home, readTextFile } from "herdr";

export async function dactyl(args, options) {
  const updater = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  const beside = updater.replace(/clients\/linux\/setup\/update\.py$/, "compat/rex-cli/dactyl");
  const ways = [...(beside && beside !== updater ? [["python3", [beside]]] : []), [`${home()}/.local/bin/dactyl`, []], ["dactyl", []]];
  let last = null;
  for (const [command, first] of ways) {
    try {
      const r = await exec(command, [...first, ...args], options);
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
