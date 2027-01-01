// has a move made by what runs the session's programs: this computer's core, another machine's, or a Rex server
import { terminals } from "herdr";
import { dactyl, dactylWith } from "./dactyl-command.js";
import { arrange, serverName } from "./dactyl-rexhost.js";

const HERE = 15000;
// the command looks for the outcome for a while when the connection drops
const THERE = 90000;
const serverOfRex = (on) => (on.startsWith("rex:") ? on.slice(4) : null);
export const nameOn = (on) => (serverOfRex(on) ? serverName(serverOfRex(on)) : on);

const COMMAND = {
  move: ({ tab, to }) => ["window", "move", `window:${tab}`, `--to=session:${to}`],
  join: ({ tab, way, beside }) => ["window", "join", `window:${tab}`, way, `block:${beside}`],
  part: ({ terminal, after, label, to }) => ["block", "part", `block:${terminal}`, ...(after === undefined ? [] : after === null ? ["--index=1"] : [`--after=window:${after}`]),
    ...(label ? [`--label=${label}`] : []), ...(to ? [`--to=session:${to}`] : [])],
};

// job.do is move, join, part or undo. beside and terminal are addresses, the rest the window's ids
export async function ask(on, job) {
  const r = await asked(on, job);
  return { ...r, ended: Boolean(on) && r.code < 0 };
}

function asked(on, job) {
  const rex = serverOfRex(on);
  if (rex) {
    const block = (address) => terminals().find((t) => t.address === address)?.labels?.["rex.block"];
    return arrange(rex, JSON.stringify({ ...job, beside: block(job.beside), block: block(job.terminal) }));
  }
  const at = on ? ["-S", on] : [];
  const how = { timeout: on ? THERE : HERE };
  return job.do === "undo" ? dactylWith(JSON.stringify(job.undo), [...at, "window", "restore", "--json"], how) : dactyl([...at, ...COMMAND[job.do](job), "--json"], how);
}

// the tab a move made or went to, as the window calls it
export function tabIn(on, { window_id }) {
  const id = window_id.replace(/^window:/, "");
  return on && !serverOfRex(on) ? `${on}/${id}` : id;
}

// whether the connection or the time limit ended it before it was told what became of the move
export const unknown = (r) => r.ended || (r.code === 4 && /not known/.test(r.stderr));
