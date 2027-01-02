// tab names taken from where a tab is: its worktree's folder or its git branch
import { shared } from "herdr";

export const MODE = "dactyl.tabs.name";
export const PLACES = "dactyl.tabs.places";

export const placeMode = () => ["folder", "branch"].find((m) => m === shared(MODE)) ?? null;

export function placeOfTab(id) {
  const mode = placeMode();
  return mode ? shared(PLACES)?.[id]?.[mode] ?? null : null;
}
