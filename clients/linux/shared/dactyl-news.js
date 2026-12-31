// what changed in each version, which of it this person has seen, and the card that offers it after an update
import { appHome, readTextFile, shared, setShared, openOverlay, checking, settings, layout, layoutOptions, closeOverlay } from "herdr";
import * as fs from "fs/promises";
import { installedVersion, windowPid, STATE } from "./dactyl-update.js";
import { SECTIONS } from "./dactyl-open-settings.js";
import { fitWidth } from "./dactyl-fit.js";

const SEEN = "dactyl.news.seen";
const OFFER = "dactyl.news.offer";
const MOD = "dactyl-whats-new";
const VERSION = /^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$/;
export const CARD = { width: 300, edge: 16 };

const isNumber = (part) => /^\d+$/.test(part);

function comparePart(a, b) {
  if (a === undefined || b === undefined) return a === b ? 0 : a === undefined ? -1 : 1;
  if (isNumber(a) && isNumber(b)) return Number(a) - Number(b);
  if (isNumber(a) !== isNumber(b)) return isNumber(a) ? -1 : 1;
  return a < b ? -1 : a > b ? 1 : 0;
}

// below 0 when a is the older one. 1.0.0-beta.2 comes before 1.0.0, as in update.py
export function compare(a, b) {
  const [x, y] = [VERSION.exec(a), VERSION.exec(b)];
  if (!x || !y) throw new Error(`not a version: ${x ? b : a}`);
  for (const i of [1, 2, 3]) if (x[i] !== y[i]) return Number(x[i]) - Number(y[i]);
  if (!x[4] || !y[4]) return x[4] ? -1 : y[4] ? 1 : 0;
  const [p, q] = [x[4].split("."), y[4].split(".")];
  for (let i = 0; i < Math.max(p.length, q.length); i++) {
    const by = comparePart(p[i], q[i]);
    if (by) return by;
  }
  return 0;
}

export const newestFirst = (names) => names.filter((n) => VERSION.test(n)).sort((a, b) => compare(b, a));

// "offer", "mark" to only remember the version, or null. began is the version this window started with, if known
export function decide({ newest, seen, first, wanted, began }) {
  if (!newest) return null;
  if (first) return "mark";
  if (seen && VERSION.test(seen) && compare(newest, seen) <= 0) return null;
  // files are replaced under a running window: the new version is there once it was opened again
  if (began && VERSION.test(began) && compare(began, newest) < 0) return null;
  return wanted ? "offer" : "mark";
}

const text = (v) => (typeof v === "string" ? v.trim() : "");
const TITLES = Object.fromEntries(SECTIONS);

// where a change is turned off or set up: a row of a settings section, or a search in Keyboard
function settingOf(s) {
  if (!TITLES[text(s?.section)]) return null;
  return { section: text(s.section), row: text(s.row) || null, find: text(s.find) || null, label: text(s.label) };
}

export const settingPath = (s) => ["Settings", TITLES[s.section], s.label].filter(Boolean).join(" > ");

export function parseNotes(source, version) {
  let d;
  try { d = JSON.parse(source); } catch { return null; }
  const at = (name) => (text(name) ? `mods/${MOD}/releases/${version}/${text(name)}` : null);
  const highlights = (Array.isArray(d?.highlights) ? d.highlights : []).filter((h) => text(h?.title) && text(h?.text)).map((h) => ({
    title: text(h.title), text: text(h.text), clip: at(h.clip), still: at(h.still), seconds: Number(h.seconds) || 0, setting: settingOf(h.setting),
  }));
  const also = (Array.isArray(d?.also) ? d.also : []).map((a) => ({ text: text(a?.text ?? a), setting: settingOf(a?.setting) })).filter((a) => a.text);
  if (!highlights.length && !also.length) return null;
  return { version, summary: text(d.summary), picture: at(d.picture) ?? highlights.find((h) => h.still)?.still ?? null, highlights, also };
}

const folder = () => `${appHome()}/mods/${MOD}/releases`;

export async function versions() {
  try { return newestFirst(await fs.readdir(folder())); } catch { return []; }
}

export async function notesOf(version) {
  return parseNotes(await readTextFile(`${folder()}/${version}/notes.json`), version);
}

export const offering = () => shared(OFFER) !== false;
export const setOffering = (on) => setShared(OFFER, on);

export function markSeen(version) {
  const seen = shared(SEEN);
  if (checking() || !version || (VERSION.test(seen ?? "") && compare(version, seen) <= 0)) return;
  setShared(SEEN, version);
}

export const wasSeen = (version) => VERSION.test(shared(SEEN) ?? "") && compare(version, shared(SEEN)) <= 0;

const side = () => layout()?.children?.find((n) => n.id === "sidebar");

// under the pane header at the right end of the bar, so a prompt at the bottom of a terminal stays in view
export function placeOf(barWidth) {
  const at = side();
  const left = at && !at.hidden && layoutOptions().sidebar !== "right" ? at.size?.px ?? 272 : 0;
  // a place is in window px, a width is not
  const zoom = Number(settings()?.zoom) || 1;
  return { x: Math.max(8, Math.round(barWidth - (CARD.width + CARD.edge - left) * zoom)), y: Math.round((layoutOptions().bar === "bottom" ? 48 : 100) * zoom) };
}

export class NewsOffer {
  start(cx, first) {
    if (checking()) return;
    cx.spawn(async () => {
      const [newest] = await versions();
      if (!first && (!newest || wasSeen(newest))) return;
      const stored = shared(STATE);
      const began = stored?.pid && stored.pid === await windowPid() ? stored.started : null;
      const next = decide({ newest, seen: shared(SEEN), first, wanted: offering(), began });
      if (next === "mark") return markSeen(newest);
      if (next !== "offer") return;
      const notes = await notesOf(newest);
      if (!notes) return;
      const installed = await installedVersion().catch(() => null);
      this.props = { offer: { ...notes, installed: installed ?? newest } };
      this.show();
    });
  }

  // the bar's width is the only size a mod is told, and it changes with the window
  resized(width, cx) {
    if (width === this.width) return;
    this.width = width;
    if (!this.shown) return this.show();
    cx.timer.after(200, () => {
      if (width === this.width) this.show();
    });
  }

  show() {
    const { offer } = this.props ?? {};
    if (!offer || !this.width || wasSeen(offer.version)) return;
    // an open one keeps its place, so it is closed first
    if (this.shown) closeOverlay(this.shown);
    this.shown = null;
    // over a small terminal it would cover the text
    if (fitWidth(CARD.width * 2) < CARD.width * 2) return;
    this.shown = openOverlay({ mod: MOD, kind: "window", key: MOD, frame: "none", width: CARD.width, at: placeOf(this.width), props: this.props });
  }
}
