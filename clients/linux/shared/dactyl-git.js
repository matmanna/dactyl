// every git call the window makes, run in a session's folder
import { exec } from "herdr";

// a folder's own config can name a program for git to ask about changes, and a status would write the index and run its hooks
const OPTIONS = ["-c", "core.fsmonitor=false", "--no-optional-locks"];

export const git = (args, options) => exec("git", [...OPTIONS, ...args], options);
