// only a mod can raise the window, so a notification's click opens this one, which goes away
import { View, div } from "gpui-kit";
import { closeOverlay, props, checking } from "herdr";

export default class DactylRaise extends View {
  init(_props, cx) {
    if (checking()) return;
    cx.spawn(async () => {
      globalThis.window?.activate_window();
      closeOverlay(props()?.overlay);
    });
  }

  render() {
    return div();
  }
}
