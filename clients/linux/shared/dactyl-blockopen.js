// lists custom blocks through the installed dactyl command, and has the window start them
import { exec, run, panes, spaces, shared, setShared, notify, appHome, home, readTextFile, checking } from "herdr";
import { parseBlocks, parseProblem, refusal, restartable, restartArgs, printArgs, targetFor, placeCommand, editorArgs } from "./dactyl-blocks.js";
import { STARTING } from "./dactyl-icons.js";

const KEY = "dactyl.blocks";
const PROBLEM = "dactyl.blocks.problem";
export const FORM = "dactyl.blocks.form";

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

export const problem = () => shared(PROBLEM) ?? null;

async function onCore() {
  return ((await readTextFile(`${appHome()}/dactyl/core`)) ?? "").trim() !== "herdr";
}

// true when the list or init.lua's error changed. a herdr-core window has no blocks
export async function loadBlocks() {
  if (checking()) return false;
  let next = null;
  let wrong;
  try {
    if (!(await onCore())) [next, wrong] = [[], null];
    else {
      const [types, check] = await Promise.all([
        dactyl(["block", "types", "--json"], { timeout: 20000 }),
        dactyl(["config", "check", "--json"], { timeout: 20000 }),
      ]);
      next = parseBlocks(types.stdout);
      wrong = parseProblem(check.stdout);
    }
  } catch {}
  let changed = false;
  if (next && JSON.stringify(next) !== JSON.stringify(blocks())) { setShared(KEY, next); changed = true; }
  if (wrong !== undefined && JSON.stringify(wrong) !== JSON.stringify(problem())) { setShared(PROBLEM, wrong); changed = true; }
  return changed;
}

export const openProblem = () => {
  const p = problem();
  if (p) run(spaces().length ? "terminal.open" : "space.new", editorArgs(p));
};

// notify returns the toast's id, which a caller must not take for an error
function failed(title, body) {
  notify({ title, body, level: "error" });
  return null;
}

const lastLine = (r) => (r.stderr || r.stdout).trim().split("\n").pop().replace(/^(rex|Error): /, "");

export async function restartBlock(block) {
  const title = `${block.title} did not restart`;
  try {
    const r = await dactyl(restartArgs(block), { timeout: 30000 });
    if (r.code !== 0) return failed(title, lastLine(r));
    await loadBlocks();
    notify({ title: `${block.title} restarted`, level: "success" });
  } catch (e) {
    failed(title, String(e?.message ?? e));
  }
  return null;
}

export function askOptions(block, where = {}) {
  setShared(FORM, { flavor: block.flavor, ...where, at: Date.now() });
  run("mod.open", { name: "dactyl-block-form" });
  return null;
}

// null once the window has been asked to start it, else what to say
export async function startBlock(block, where = {}, options = undefined) {
  const to = targetFor(panes(), spaces(), where);
  if (to.space?.machine) return "Custom blocks run on this computer, so they cannot open in a session on another machine.";
  try {
    const r = await dactyl(printArgs(block, options), { timeout: 30000 });
    if (r.code !== 0) return lastLine(r);
    setShared(STARTING, { title: block.title, at: Date.now(), before: panes().map((p) => p.terminal) });
    run(...placeCommand(where.place ?? "right", JSON.parse(r.stdout).argv, to));
  } catch (e) {
    return String(e?.message ?? e);
  }
  return null;
}

// what choosing a block does: restart it, ask for what it needs, or start it
export async function openBlock(block, where = {}) {
  if (restartable(block)) return restartBlock(block);
  const no = refusal(block);
  if (no) return failed(no.title, no.body);
  if (block.needs.length) return askOptions(block, where);
  const error = await startBlock(block, where);
  return error ? failed(`${block.title} did not open`, error) : null;
}
