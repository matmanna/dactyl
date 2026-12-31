// the parts of the window that a setting can hide, and a key shows
import { layoutOptions, shared, setShared, notify } from "herdr";
import { setOption } from "./dactyl-arrange.js";

const REVEALED = "dactyl.revealed";
const PARTS = {
  bar: { option: "bar_hidden", shown: false, title: "The tab bar is not hidden" },
  headers: { option: "pane_headers", shown: "always", title: "Pane headers are not hidden" },
};

// the first press shows the part, the next one puts back what was chosen in settings
export function reveal(part) {
  const { option, shown, title } = PARTS[part];
  const { [option]: before, ...rest } = shared(REVEALED) ?? {};
  const now = layoutOptions()[option];
  if (now !== undefined && now !== shown) {
    setShared(REVEALED, { ...rest, [option]: now });
    return setOption(option, shown);
  }
  if (before !== undefined) {
    setShared(REVEALED, rest);
    return setOption(option, before);
  }
  notify({ title, body: "Settings > Layout has the choice", level: "info", timeout: 4000 });
}
