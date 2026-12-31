// run: node clients/linux/tools/test-start.mjs
// before the window has the sessions, nothing says there are none
import { eq, finish } from "./harness.mjs";
import { world, draw, load, cx, said, byId } from "./drawn.mjs";

const spaces = world.spaces;
const views = { bar: await draw("topbar.js"), side: await draw("sidebar.js") };
const texts = (state, list) => {
  world.machines = [{ name: null, layout: state }];
  world.spaces = list;
  return [said(byId(views.side(), "studio-list")), said(byId(views.bar(), "tb-device"))[0]];
};
eq("sessions not known yet: nothing", texts("loading", []), [[], ""]);
eq("none: the list says so", texts("ready", [])[0], ["No sessions yet"]);
const [list, title] = texts("ready", spaces);
eq("known: they are listed", [list.includes("shop"), list.includes("blog"), title], [true, true, "shop"]);

const filtered = new (await load("sidebar.js")).default();
filtered.init({}, cx);
filtered.needle = () => "zz";
world.machines = [{ name: null, layout: "ready" }, { name: "box", layout: "loading" }];
eq("a filter that finds nothing says so, also while a machine is read", said(byId(filtered.render(cx), "studio-list")), ["No matches"]);
finish();
