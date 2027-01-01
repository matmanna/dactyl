// run: node clients/linux/tools/test-scrollbar.mjs
// every long list has the shared scrollbar, and the one a list draws for itself can be scrolled by
import { readFileSync, readdirSync } from "node:fs";
import { eq, check, finish } from "./harness.mjs";
import { load, clock, cx, walk, byId, fire, last, calls } from "./drawn.mjs";

const { scrollbar, ListBar, thumb, STAY } = await load("dactyl-scrollbar.js");
const { div } = await load("gpui.js");
const t = H.theme();

const root = new URL("..", import.meta.url).pathname;
const files = ["mods", "shared"].flatMap((d) => readdirSync(root + d, { recursive: true }).filter((n) => n.endsWith(".js")).map((n) => `${d}/${n}`));
const bare = files.flatMap((n) => {
  const text = readFileSync(root + n, "utf8");
  const areas = text.match(/overflow_y_scroll\(\)/g)?.length ?? 0;
  return areas > (text.match(/scrollbar\(["`i]/g)?.length ?? 0) ? [n] : [];
});
eq("only a notice's two lines scroll without a bar", bare, ["mods/dactyl-toast/main.js"]);

const area = div().id("list");
const boxed = walk(scrollbar("list", area));
check("the bar has the name of its area and lies beside it", boxed.includes(area) && boxed.some((n) => n.kind === "scrollbar" && n.args[0] === "list"));

const barOf = (tree) => walk(tree).find((n) => n.kind === "scrollbar");
eq("it can move out over the padding, off the buttons of the rows", [calls(barOf(scrollbar("list", div().id("list"), true, 8)), "right"), calls(barOf(scrollbar("list", div().id("list"))), "right")], [[[-8]], []]);

const long = { top: 0, view: 400, content: 4000 };
const end = thumb({ ...long, top: 3600 });
check("the thumb goes from end to end", thumb(long).at === 4 && end.at + end.tall === 396, end);

const bar = new ListBar();
let top = 0;
const go = (y) => { top = Math.max(0, Math.min(y, 3600)); };
const draw = () => bar.draw("bar", t, { ...long, top }, go);
const seen = () => (draw().kids ?? []).length === 1;
eq("quiet at first", seen(), false);
bar.wake(cx);
eq("there while the list moves", seen(), true);
clock.pass(STAY + 1, cx);
eq("and gone afterwards", seen(), false);
const hover = calls(draw(), "on_hover")[0][0];
hover(true, cx);
eq("there under the pointer", seen(), true);
hover(false, cx);
const press = (y) => fire(draw(), "on_mouse_down", "left", { position: { x: 0, y: 100 + y }, local_position: { x: 5, y } });
press(300);
eq("a press below the thumb goes a page on", top, 400);
top = 0;
press(10);
fire(draw(), "on_window_mouse_move", { position: { x: 90, y: 110 + 50 } });
eq("a drag moves the list with the thumb", Math.round(top), Math.round(50 * thumb(long).each));
fire(draw(), "on_window_mouse_up", "left", {});
eq("until the button is let go", calls(draw(), "on_window_mouse_move").length, 0);

// a press is told in window px, and the thumb is drawn in the px before zoom
{
  const was = H.settings;
  const end = thumb(long).at + thumb(long).tall;
  for (const zoom of [0.5, 1.5]) {
    H.settings = () => ({ zoom });
    top = 0;
    press((end - 2) * zoom);
    eq(`at zoom ${zoom} a press on the thumb holds it`, top, 0);
    fire(draw(), "on_window_mouse_up", "left", {});
    press((end + 2) * zoom);
    eq(`at zoom ${zoom} one below it goes a page on`, top, 400);
  }
  H.settings = was;
}
finish();
