// run: node clients/linux/tools/test-zoom.mjs
// the window tells sizes in window px, and what a mod draws is scaled by zoom
import { eq, finish } from "./harness.mjs";
import { load, cx, byId, fire, world } from "./drawn.mjs";

world.options = { bar_tabs: "always" };
H.settings = () => ({ zoom: 1.5 });
const view = new (await load("topbar.js")).default();
view.init({}, cx);
fire(byId(view.render(cx), "tb-size-one"), "on_size_change", { width: 150, height: 32 });
eq("a tab's slot is kept in the px it is drawn with", view.slots.sizes.get("one"), 100);
eq("and a drag over the bar gets it in window px", view.tabsAt().widths[0], 150);
finish();
