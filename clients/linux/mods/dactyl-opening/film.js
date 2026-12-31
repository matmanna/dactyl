// the opening of the first start: the mascot rises into the sky, then the whole picture shrinks into the icon of the
// welcome page. times are seconds, the art is 64 units wide
export const T = { rise: 0.1, eye: 0.35, flat: 0.55, shrink: 0.8, lead: 0.3, title: 1.2, rows: 1.24, end: 1.65 };
export const ART = 64;
// the mascot goes on below its picture, for when the spring lifts it too far
export const DEEP = 70;
// and has nothing above this
export const TOP = 4;
const ROUND = 15 / 64;
const LOW = 41;

export const mix = (a, b, p) => a + (b - a) * p;
const clamp = (x) => Math.min(1, Math.max(0, x));

// 0 to 1 from t = 0, past 1 and back when z is below 1
export function spring(t, w, z) {
  if (t <= 0) return 0;
  const d = w * Math.sqrt(1 - z * z);
  return 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + ((z * w) / d) * Math.sin(d * t));
}

export const lift = (t) => LOW * (1 - spring(t - T.rise, 15, 0.74));
export const lid = (t) => clamp(spring(t - T.eye, 34, 0.8));

// slow, then fast, then a spring that goes on at the speed reached
export function shrunk(t) {
  const u = t - T.shrink;
  const half = 0.5;
  if (u <= 0) return 0;
  if (u < T.lead) return half * (u / T.lead) ** 3;
  const v = (3 * half) / T.lead, s = u - T.lead, w = 19, z = 0.7, d = w * Math.sqrt(1 - z * z), left = 1 - half;
  return 1 - Math.exp(-z * w * s) * (left * Math.cos(d * s) + ((z * w * left - v) / d) * Math.sin(d * s));
}

// the square picture over a window: it covers all of it first and is the icon at the end. icon: { x, y, size }
export function square(t, width, height, icon) {
  const side = Math.max(width, height);
  const from = { x: (width - side) / 2, y: (height - side) / 6, size: side };
  if (t >= T.end) return { ...icon, round: icon.size * ROUND };
  const size = side * (icon.size / side) ** shrunk(t);
  const p = (side - size) / Math.max(1, side - icon.size);
  return { x: mix(from.x, icon.x, p), y: mix(from.y, icon.y, p), size, round: size * ROUND * (1 - (1 - clamp(p)) ** 1.7) };
}

// the window has no smaller copies of a picture to draw from, so there is one for each stage. it keeps every picture
// until it closes, at about three times its pixels in memory, so none is larger than this
export const PICTURES = [1200, 600, 300, 224];
export const pictureFor = (size, scale) => PICTURES.findLast((n) => n >= size * scale * 0.98) ?? PICTURES[0];
