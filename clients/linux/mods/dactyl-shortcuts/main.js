// a key or the palette can only open a mod by name, so this one opens settings at Keyboard and goes away
import { View, div } from "gpui-kit";
import { closeOverlay, props, checking } from "herdr";
import { openSettings } from "./dactyl-open-settings.js";

export default class DactylShortcuts extends View {
  init(_props, cx) {
    if (checking()) return;
    cx.spawn(async () => {
      openSettings("keyboard");
      closeOverlay(props()?.overlay);
    });
  }

  render() {
    return div();
  }
}
