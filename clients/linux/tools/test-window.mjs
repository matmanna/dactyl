// run: node clients/linux/tools/test-window.mjs
import { tabsInBar, unlistedSession } from "../shared/dactyl-bar.js";
import { noticeOf } from "../shared/dactyl-notice.js";

let failed = 0;
const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${name.padEnd(62)}${ok ? "yes" : `NO  got ${JSON.stringify(got)} want ${JSON.stringify(want)}`}`);
};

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

eq("an agent toast is titled by where it is",
  noticeOf({ title: "Claude Code needs you", body: "web / 1" }, { where: "web", state: "blocked", line: "Needs permission: cargo test" }),
  { title: "web", body: "Needs permission: cargo test", copy: null });
eq("a finished agent that said nothing", noticeOf({ title: "x" }, { where: "web", state: "done", line: "" }).body, "Finished");
eq("an error with nowhere to go can be copied", noticeOf({ title: "t", body: "boom", level: "error" }, null).copy, "boom");
eq("an error that goes somewhere cannot", noticeOf({ title: "t", body: "boom", level: "error", action: { name: "a" } }, null).copy, null);
eq("a machine login offers the command", noticeOf({ body: "box needs login; run hc machine login box" }, null).copy, "hc machine login box");

process.exit(failed ? 1 : 0);
