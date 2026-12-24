// run: node clients/linux/tools/test-hold.mjs
// drives the hold that opens a tab under a drag from another program, with a hand-cranked clock
import { copyFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const to = join(mkdtempSync(join(tmpdir(), "hold-")), "hold.mjs");
copyFileSync(new URL("../shared/dactyl-hold.js", import.meta.url), to);
const { DragHold, HOLD, openHeld } = await import(to);

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };

let now, due, opened, hold;
const cx = { notify() {}, timer: { after: (ms, run) => due.push({ at: now + ms, run }) } };
const fresh = () => { now = 0; due = []; opened = []; hold = new DragHold(); };
const wait = (ms) => {
  now += ms;
  const ready = due.filter((x) => x.at <= now);
  due = due.filter((x) => x.at > now);
  for (const x of ready) x.run(cx);
};
const over = (id, ...button) => hold.move(id, button.length ? button[0] : "left", () => opened.push(id), cx);
const at = (x, y) => ({ local_position: { x, y }, bounds: { width: 100, height: 30 } });

fresh(); over("a"); wait(HOLD - 1);
check("nothing opens before the hold is over", !opened.length && hold.lit === "a");
wait(1); over("a"); wait(HOLD * 3);
check("it opens once however long it stays", opened.join() === "a" && hold.lit === null);

fresh(); over("a"); wait(100); over("a"); wait(100); over("a"); wait(300);
check("moving within a target does not restart the hold", opened.join() === "a");

fresh(); over("a"); wait(400); hold.track("a", at(50, 40), cx); wait(HOLD);
check("moving off cancels", !opened.length && hold.id === null && hold.lit === null);

fresh(); over("a"); hold.track("a", at(99, 29), cx); wait(HOLD);
check("the edge of the box still counts", opened.join() === "a");

fresh(); over("a"); wait(300); over("b"); wait(300); over("c"); wait(HOLD);
check("crossing several opens only the one held", opened.join() === "c");

fresh(); over("a"); wait(300); hold.move("b", "left", null, cx); wait(HOLD);
check("a target with nothing to switch to stays unlit and ends the last hold", !opened.length && hold.lit === null);

fresh(); hold.press(cx); over("a"); over("b"); wait(HOLD);
check("a drag that began in the window does nothing", !opened.length && hold.lit === null);
hold.release(cx); over("a"); wait(HOLD);
check("after the release a drag from outside works again", opened.join() === "a");

fresh(); hold.press(cx); over("a", undefined); over("a"); wait(HOLD);
check("a move with no button forgets a press whose release was lost", opened.join() === "a");

fresh(); over("a", "right"); over("a", undefined); wait(HOLD);
check("a plain or right button move does nothing", !opened.length);

fresh(); over("a"); wait(200); hold.leave("a", cx); wait(HOLD);
check("the drag leaving the window cancels", !opened.length);

fresh(); over("a"); wait(200); hold.release(cx); wait(HOLD);
check("a drop cancels the pending switch", !opened.length);

const spaces = [{ id: "s", active: false, tabs: [{ id: "t" }, { id: "away", settled: true }] }];
const ran = (space, tab, list = spaces) => { const out = []; openHeld(list, (c, a) => out.push(`${c} ${a.id}`), space, tab); return out.join(); };
check("a tab in another session selects both", ran("s", "t") === "space.select s,tab.select t");
check("a tab in the shown session selects the tab", ran("s", "t", [{ ...spaces[0], active: true }]) === "tab.select t");
check("a session row selects the session", ran("s") === "space.select s");
check("put away and closed tabs are skipped", ran("s", "away") === "" && ran("s", "gone") === "" && ran("x", "t") === "");

process.exit(bad ? 1 : 0);
