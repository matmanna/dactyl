// run: node clients/linux/tools/test-fit.mjs
// small windows: the sidebar goes and comes back, the bar leaves out what does not fit, popups draw themselves smaller
import { eq, finish } from "./harness.mjs";
import { world, draw, byId, calls, last, load, clock, ran } from "./drawn.mjs";

let size = null;
globalThis.window = { viewport_size: () => size };
const { SideFold, FOLDED, fitWidth, fitHeight, fitRows } = await load("dactyl-fit.js");
const side = world.layout.children[0];
globalThis.H.run = (name, args) => {
  world.ran.push([name, args]);
  if (args.id !== "sidebar") return;
  if (name === "layout.resize") side.size.px = args.px;
  else side.hidden = name === "layout.hide";
};

eq("no size known: as asked", [fitWidth(620), fitHeight(560), fitRows(10, 32, 84)], [620, 560, 10]);
size = { width: 480, height: 360 };
eq("a small window: what fits", [fitWidth(620), fitHeight(560), fitRows(10, 32, 84)], [464, 306, 6]);
size = { width: 40, height: 40 };
eq("never no row", fitRows(10, 32, 84), 1);

const fold = new SideFold();
const cx = { timer: { after: (_ms, run) => run() } };
const at = (width) => {
  size = { width, height: 700 };
  fold.resized();
  fold.drawn(!side.hidden, cx);
  return [Boolean(side.hidden), side.size.px];
};
const press = (hidden) => { side.hidden = hidden; fold.drawn(!hidden, cx); return [Boolean(side.hidden), side.size.px]; };
side.size.px = 300;
eq("a wide window keeps it", at(1000), [false, 300]);
eq("a narrow one folds it", [at(600), world.shared[FOLDED]], [[true, 300], 300]);
eq("the width brings it back", [at(1000), world.shared[FOLDED]], [[false, 300], null]);
at(340);
eq("opened by hand it leaves room for its button", press(false), [false, 280]);
eq("and stays while the window is narrow", at(350), [false, 280]);
eq("a wide window gives it its width back", at(1000), [false, 300]);
press(true);
at(500);
eq("one shut by hand stays shut", at(1000), [true, 300]);
size = null;
side.size.px = 272;
ran();

const bar = await draw("topbar.js");
const shows = (width) => {
  last(byId(bar(), "dactyl-topbar"), "on_size_change")?.({ width }, { notify() {} });
  const tree = bar();
  return ["tb-sidebar", "tb-device", "tb-tabs", "tb-palette", "tb-activity", "tb-ports"].filter((id) => byId(tree, id)).map((id) => id.slice(3));
};
eq("a wide bar has it all", shows(900), ["sidebar", "device", "tabs", "palette", "activity", "ports"]);
eq("a narrow one the palette", shows(260), ["sidebar", "device", "tabs", "palette"]);
eq("a very narrow one the first ones", shows(100), ["sidebar", "device", "tabs"]);
const ends = (width) => { shows(width); const ids = (byId(bar(), "dactyl-topbar").kids ?? []).map((k) => last(k, "id")).filter((id) => !["tb-presses", "tb-copies"].includes(id)); return [ids[0], ids.at(-1)]; };
world.options.sidebar = "right";
eq("the button of a sidebar at the right stays in view beside it", [ends(900), ends(60)], [["tb-device", "tb-sidebar"], ["tb-sidebar", "tb-tabs"]]);
world.options.sidebar = undefined;
world.window = { buttons: true };
eq("window buttons take their part", shows(400), ["sidebar", "device", "tabs", "palette"]);

const { NewsOffer } = await load("dactyl-news.js");
const offer = new NewsOffer();
offer.props = { offer: { version: "9.9.9" } };
const cards = (width) => {
  size = { width, height: 700 };
  world.opened.length = 0;
  offer.resized(width, cx);
  return world.opened.length;
};
eq("the card about an update waits for room", [cards(500), cards(1000)], [0, 1]);
finish();
