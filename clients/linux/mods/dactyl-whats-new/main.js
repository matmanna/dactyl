import { View } from "gpui-kit";
import { props } from "herdr";
import { Offer } from "./offer.js";
import { Tour } from "./tour.js";

export default class DactylWhatsNew extends View {
  init(_props, cx) {
    this.part = props()?.offer ? new Offer(cx) : new Tour(cx);
  }

  render(cx) {
    return this.part.render(cx);
  }
}
