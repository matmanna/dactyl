// lists and opens custom blocks through the installed dactyl command, as a terminal would
import { exec, run, panes, spaces, shared, setShared, notify, appHome, home, readTextFile, checking } from "herdr";
import { parseBlocks, refusal, blockArgs, anchorFor } from "./dactyl-blocks.js";

const KEY = "dactyl.blocks";

export const blocks = () => (Array.isArray(shared(KEY)) ? shared(KEY) : []);

async function dactyl(args, options) {
  const updater = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  const beside = updater.replace(/clients\/linux\/setup\/update\.py$/, "compat/rex-cli/rex");
  const ways = [...(beside && beside !== updater ? [["python3", ["-B", beside]]] : []), [`${home()}/.local/bin/dactyl`, []], ["dactyl", []]];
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

// true when the list changed. a herdr-core window has no blocks
export async function loadBlocks() {
  if (checking()) return false;
  let next = null;
  try {
    const core = ((await readTextFile(`${appHome()}/dactyl/core`)) ?? "").trim();
    next = core === "herdr" ? [] : parseBlocks((await dactyl(["block", "types", "--json"], { timeout: 20000 })).stdout);
  } catch {}
  if (!next || JSON.stringify(next) === JSON.stringify(blocks())) return false;
  setShared(KEY, next);
  return true;
}

// notify returns the toast's id, which a caller must not take for an error
function failed(title, body) {
  notify({ title, body, level: "error" });
  return null;
}

export async function openBlock(block, wanted) {
  const no = refusal(block);
  if (no) return failed(no.title, no.body);
  const title = `${block.title} did not open`;
  const { space, pane } = anchorFor(panes(), spaces(), wanted);
  if (space?.machine) return failed(title, "Blocks open only in sessions on this computer.");
  if (!pane) return failed(title, "Open a terminal in this tab first. The block opens beside it.");
  try {
    let r;
    try {
      r = await dactyl(blockArgs(block, pane.terminal), { cwd: pane.cwd ?? undefined, timeout: 30000 });
    } catch {
      // the pane's folder may be gone
      r = await dactyl(blockArgs(block, pane.terminal), { timeout: 30000 });
    }
    if (r.code !== 0) return failed(title, (r.stderr || r.stdout).trim().split("\n").pop().replace(/^(rex|Error): /, ""));
    const made = String(JSON.parse(r.stdout).block_ids?.[0] ?? "").replace(/^block:/, "");
    if (panes().some((p) => p.terminal === made)) run("pane.focus", { terminal: made });
  } catch (e) {
    failed(title, String(e?.message ?? e));
  }
  return null;
}
