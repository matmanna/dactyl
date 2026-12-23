// each tab is listed in one place: under its session in the sidebar, or else in the bar
export function tabsInBar({ always, shown, activity, session, unlisted }) {
  return always || !shown || activity || (Boolean(session) && unlisted === session);
}

// the shown session, when the open sidebar leaves its tabs out: folded, or inside a folded group
export function unlistedSession(session, folded, groupFolded) {
  if (!session) return null;
  return groupFolded || (folded && (session.tabs ?? []).length > 1) ? session.id : null;
}
