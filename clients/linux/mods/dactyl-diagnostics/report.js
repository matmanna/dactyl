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

export function sections({ status, versions, core, log }) {
  const errors = errorsOf(status);
  return [
    { title: "Errors", lines: !errors ? ["Could not read the window's status"] : errors.length ? errors : ["None"] },
    { title: "Versions", lines: versions },
    { title: "Core", lines: core },
    { title: "Window", lines: strip(status).split("\n").filter((l) => l.trim()).slice(0, 40) },
    { title: "Log", lines: log },
  ];
}
