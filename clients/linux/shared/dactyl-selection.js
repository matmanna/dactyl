// tells lua scripts what was selected, only while one of them asks
import { terminals, terminalRows, readTextFile, writeTextFile, appHome } from "herdr";

const STEP = 150;
const SETTLED = 2;
// scripts look several times in this time, and the text does not stay on disk
const KEPT = 2000;
const MAX_ROWS = 5000;

const ordered = (s) => (s.start.row < s.end.row || (s.start.row === s.end.row && s.start.col <= s.end.col) ? [s.start, s.end] : [s.end, s.start]);

export function selectedText(address, selection) {
  const [from, to] = ordered(selection);
  let text = "";
  for (let row = from.row; row <= to.row && row < from.row + MAX_ROWS; row += 128) {
    const got = terminalRows(address, row, Math.min(128, to.row - row + 1));
    if (!got) return "";
    got.rows.forEach((line, i) => {
      const at = row + i;
      let col = 0;
      let out = "";
      for (const cell of line.cells) {
        if ((at > from.row || col >= from.col) && (at < to.row || col <= to.col)) out += cell.text || " ";
        col += cell.wide ? 2 : 1;
      }
      text += line.wrapped && at < to.row ? out : out.trimEnd() + (at < to.row ? "\n" : "");
    });
  }
  return text;
}

export class SelectionWatch {
  constructor() {
    this.until = 0;
    this.path = `${appHome()}/dactyl/selection/copied.json`;
  }

  async write(text) {
    await writeTextFile(this.path, text, await readTextFile(this.path)).catch(() => {});
  }

  // asked again before the time is over by a script that still listens
  watch(seconds, cx) {
    const running = Date.now() < this.until;
    this.until = Date.now() + Math.min(Number(seconds) || 0, 120) * 1000;
    if (running) return;
    cx.spawn(async (cx) => {
      const key = (t) => (t.selection ? `${t.address} ${JSON.stringify(t.selection)}` : null);
      let told = terminals().map(key);
      let last = null;
      let same = 0;
      let written = 0;
      while (Date.now() < this.until) {
        await cx.sleep(STEP);
        if (written && Date.now() - written > KEPT) {
          await this.write("{}");
          written = 0;
        }
        const all = terminals();
        const fresh = all.find((t) => key(t) && !told.includes(key(t)));
        told = told.filter((k) => all.some((t) => key(t) === k));
        same = fresh && key(fresh) === last ? same + 1 : 0;
        last = fresh ? key(fresh) : null;
        if (!fresh || same < SETTLED) continue;
        told.push(last);
        const text = selectedText(fresh.address, fresh.selection);
        if (!text.trim()) continue;
        written = Date.now();
        await this.write(JSON.stringify({ terminal: fresh.address, text, at: written }));
      }
      await this.write("{}");
    });
  }
}
