// which presses of a key are the key still held. x11 tells of a release before every repeat, and a text field does not say if its enter is one
const PAIR = 40;
// longer than any pause before a key starts to repeat
const QUIET = 1500;

export class Held {
  // key: one that may be down already
  constructor(key = null) {
    this.downs = key ? { [key]: Date.now() } : {};
    this.ups = {};
  }

  up(e) {
    this.ups[e.key] = Date.now();
  }

  free(key) {
    delete this.downs[key];
  }

  repeats(key, held = false) {
    const now = Date.now();
    const down = this.downs[key] ?? -Infinity;
    const up = this.ups[key] ?? -Infinity;
    this.downs[key] = now;
    return held || now - up < PAIR || (up < down && now - down < QUIET);
  }
}
