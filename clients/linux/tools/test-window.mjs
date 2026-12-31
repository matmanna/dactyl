// run: node clients/linux/tools/test-window.mjs
import { eachOnce, tabsInBar, unlistedSession, dismissedByThisPress, paneLabel } from "../shared/dactyl-bar.js";
import { noticeOf } from "../shared/dactyl-notice.js";
import { eq, finish } from "./harness.mjs";

const bar = (extra) => tabsInBar({ always: false, shown: true, activity: false, session: "s", unlisted: null, ...extra });
eq("an open sidebar lists the tabs, so the bar does not", bar({}), false);
eq("a hidden sidebar gives the tabs to the bar", bar({ shown: false }), true);
eq("the activity view gives the tabs to the bar", bar({ activity: true }), true);
eq("a folded session gives its tabs to the bar", bar({ unlisted: "s" }), true);
eq("another session's fold does not", bar({ unlisted: "other" }), false);
const two = { id: "s", tabs: [{}, {}] };
eq("folded with two tabs is unlisted", unlistedSession(two, true, false), "s");
eq("unfolded is listed", unlistedSession(two, false, false), null);
eq("folded with one tab is listed: the row is the tab", unlistedSession({ id: "s", tabs: [{}] }, true, false), null);
eq("a folded group unlists its session", unlistedSession({ id: "s", tabs: [{}] }, false, true), "s");

const near = { id: "sp1" }, far = { id: "box/sp1", machine: "box" }, own = { id: "box/sp2", machine: "box" };
eq("a session with a tab on a machine is listed once", eachOnce([near, far, own]), [near, own]);
eq("unless it is the one shown there", eachOnce([near, { ...far, active: true }]).length, 2);

eq("the press that dismissed a popup does not reopen it", dismissedByThisPress({ at: 1000 }, undefined, 1000), true);
eq("shared state turns a missing owner into null", dismissedByThisPress({ at: 1000, of: null }, undefined, 1000), true);
eq("a later press opens it again", dismissedByThisPress({ at: 1000 }, undefined, 1400), false);
eq("another pane's menu button still opens", dismissedByThisPress({ at: 1000, of: 1 }, 2, 1000), false);
eq("an open popup is not a dismissed one", dismissedByThisPress({ id: "o1" }, undefined, 1000), false);

eq("a pane with no name is its program, not its terminal id", paneLabel({ title: "t5", terminal: "t5", program: { name: "Git" } }), "Git");
eq("a pane with neither is a terminal", paneLabel({ title: "t6", terminal: "t9" }), "terminal");
eq("a pane's own name wins", paneLabel({ name: "logs", program: { name: "Node" } }), "logs");
const block = (more) => ({ terminal: "t7", title: "Files", program: { key: "dactyl-block", name: "Lua block" }, ...more });
eq("a lua block pane is called by its title", paneLabel(block()), "Files");
eq("a renamed block pane keeps its name", paneLabel(block({ name: "logs" })), "logs");
eq("a block with no title yet is a lua block", paneLabel(block({ title: "t7" })), "Lua block");
eq("a labelled plugin block is called by its title", paneLabel({ terminal: "t8", program: { key: "program", name: "sh" }, labels: { "dactyl.block": "Clock" } }), "Clock");
eq("a rename still wins over the label", paneLabel({ name: "logs", terminal: "t8", program: { name: "sh" }, labels: { "dactyl.block": "Clock" } }), "logs");
eq("a python program is still Python", paneLabel({ terminal: "t8", title: "Files", program: { key: "python", name: "Python" } }), "Python");

eq("an agent toast has its tab, what happened, its project and its message",
  noticeOf({ title: "Claude Code needs you", body: "web / 1" }, { name: "Login", project: "web", state: "blocked", word: "Needs permission", message: "cargo test" }),
  { title: "Login", state: "Needs permission", project: "web", body: "cargo test", mark: "blocked", copy: null });
eq("a tab with its project's name says it once", noticeOf({ title: "x" }, { name: "web", project: "web", state: "done", word: "Finished", message: "" }).project, "");
eq("an error with nowhere to go can be copied", noticeOf({ title: "t", body: "boom", level: "error" }, null).copy, "boom");
eq("an error that goes somewhere cannot", noticeOf({ title: "t", body: "boom", level: "error", action: { name: "a" } }, null).copy, null);
eq("a machine login offers the command", noticeOf({ body: "box needs login; run hc machine login box" }, null).copy, "hc machine login box");

finish();
