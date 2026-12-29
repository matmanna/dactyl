// shows a pane in a desktop window of its own, through the installed dactyl command
import { panes, focused, notify } from "herdr";
import { dactyl, lastLine } from "./dactyl-command.js";

// a terminal program can take seconds to open its first window
export async function popOut(pane) {
  const terminal = panes().find((p) => p.pane === (pane ?? focused()?.pane))?.terminal;
  if (!terminal) return null;
  let error = null;
  try {
    const r = await dactyl(["popout", `block:${terminal}`], { timeout: 30000 });
    // it says on standard error that the pane is out already, and ends well
    error = r.code === 0 ? null : lastLine(r);
    if (!error && r.stderr.trim()) notify({ title: "This pane is already in its own window", level: "info" });
  } catch (e) {
    error = String(e?.message ?? e);
  }
  if (error) notify({ title: "The pane did not open in its own window", body: error, level: "error" });
  return null;
}
