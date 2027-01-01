const ANSI = /\u001b\[[0-9;]*[A-Za-z]/g;

export const strip = (text) => String(text ?? "").replace(ANSI, "");

export function tail(text, n) {
  return strip(text).split(/\r?\n/).filter((l) => l.trim()).slice(-n);
}

export function errorsOf(statusText) {
  try {
    const list = JSON.parse(statusText)?.errors;
    return Array.isArray(list) ? list.map((e) => (typeof e === "string" ? e : JSON.stringify(e))) : null;
  } catch {
    return null;
  }
}

const VIEWS = { DactylTopbar: "Top bar", DactylStudioSidebar: "Sidebar", DactylPaneHeader: "Pane header" };

export const cutLines = (cuts) => Object.entries(cuts ?? {})
  .map(([view, { times, at }]) => `${VIEWS[view] ?? view}: ${times}, last at ${new Date(at).toTimeString().slice(0, 8)}`);

export function sections({ status, versions, core, log, cuts }) {
  const cut = cutLines(cuts);
  const errors = errorsOf(status);
  return [
    { title: "Errors", lines: !errors ? ["Could not read the window's status"] : errors.length ? errors : ["None"] },
    ...(cut.length ? [{ title: "Unfinished draws", lines: cut }] : []),
    { title: "Versions", lines: versions },
    { title: "Core", lines: core },
    { title: "Window", lines: strip(status).split("\n").filter((l) => l.trim()).slice(0, 40) },
    { title: "Log", lines: log },
  ];
}
