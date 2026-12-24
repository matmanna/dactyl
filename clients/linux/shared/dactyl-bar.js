// each tab is listed in one place: under its session in the sidebar, or else in the bar
export function tabsInBar({ always, shown, activity, session, unlisted }) {
  return always || !shown || activity || (Boolean(session) && unlisted === session);
}

// the shown session, when the open sidebar leaves its tabs out: folded, or inside a folded group
export function unlistedSession(session, folded, groupFolded) {
  if (!session) return null;
  return groupFolded || (folded && (session.tabs ?? []).length > 1) ? session.id : null;
}

// what a pane is called: its own name, its program, a title that says something
export function paneLabel(p) {
  const title = p.title && p.title !== p.terminal && !/^t\d+$/.test(p.title) ? p.title : null;
  return p.name || blockTitle(p) || p.program?.name || title || "terminal";
}

// a plugin block is labelled with its title. a lua block's runner sets it as the terminal title, which says more than the runner's name
export const blockTitle = (p) => p?.labels?.["dactyl.block"] || (p?.program?.key === "dactyl-block" && p.title !== p.terminal && p.title) || null;

// herdr-app dismisses a popup on the press outside it, before the button under the press hears of it
export function dismissedByThisPress(record, of, now) {
  return Boolean(record?.at) && now - record.at < 200 && (record.of ?? null) === (of ?? null);
}
