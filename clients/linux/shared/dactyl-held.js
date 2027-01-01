// which presses of a key are the key still held. x11 can tell of a release before every repeat, and a text field does not say if its enter is one
const PAIR = 80;

export class Held {
  // key: one that may be down already
  constructor(key = null) {
    this.downs = new Set(key ? [key] : []);
    this.ups = {};
  }

  up(e) {
    this.ups[e.key] = Date.now();
    this.downs.delete(e.key);
  }

  knows(key) {
    return this.downs.has(key) || key in this.ups;
  }

  free(key) {
    this.downs.delete(key);
  }

  // without a release since the last press it is the same one, however long ago: a window that stalls hears nothing meanwhile.
  // after a release that another view heard, one press counts for nothing, and its own release makes the next one count
  repeats(key, held = false) {
    const down = this.downs.has(key);
    this.downs.add(key);
    return held || down || Date.now() - (this.ups[key] ?? -Infinity) < PAIR;
  }
}
