// the parts of the window that a setting can hide, and a key shows for a while
import { layoutOptions, notify } from "herdr";
import { setOption } from "./dactyl-arrange.js";

// the choice stays as it was saved: "seen" is an option of its own that wins over it
const PARTS = {
  bar: { option: "bar_hidden", seen: "bar_revealed", shown: false, title: "The tab bar is not hidden" },
  headers: { option: "pane_headers", seen: "headers_revealed", shown: "always", title: "Pane headers are not hidden" },
};
export const REVEALS = Object.values(PARTS).map((p) => p.seen);

const chosen = (part, options) => options[PARTS[part].option] ?? PARTS[part].shown;
export const canReveal = (part, options = layoutOptions()) => chosen(part, options) !== PARTS[part].shown;
export const barHidden = (options = layoutOptions()) => Boolean(options.bar_hidden && !options.bar_revealed);
export const headersHidden = (options = layoutOptions()) => options.pane_headers === "hidden" && !options.headers_revealed;
export const showBar = () => setOption("bar_hidden", false);

export function reveal(part) {
  const { seen, title } = PARTS[part];
  const options = layoutOptions();
  if (canReveal(part, options)) return setOption(seen, !options[seen]);
  notify({ title, body: "Settings > Layout has the choice", level: "info", timeout: 4000 });
}

let before = {};

// a part goes back to what was chosen when the window starts, and when another choice is made
export function settleReveals() {
  const options = layoutOptions();
  for (const part of Object.keys(PARTS)) {
    const now = chosen(part, options);
    if (before[part] !== now && options[PARTS[part].seen]) setOption(PARTS[part].seen, false);
    before[part] = now;
  }
}
