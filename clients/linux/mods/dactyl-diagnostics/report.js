const ANSI = /\u001b\[[0-9;]*[A-Za-z]/g;

export const strip = (text) => String(text ?? "").replace(ANSI, "");

export function tail(text, n) {
  return strip(text).split(/\r?\n/).filter((l) => l.trim()).slice(-n);
}

const LOG_LINES = 200;

// what to run for the window's status, its version and the end of its log. windows has no env or tail, and the window app is not on PATH there
export function questions(appHome, platform) {
  const log = `${appHome}/app.log`;
  if (!/^win/.test(platform)) {
    return { status: ["env", [`HERDR_APP_HOME=${appHome}`, "herdr-app", "status"]], version: ["herdr-app", ["--version"]], log: ["tail", ["-n", String(LOG_LINES), log]] };
  }
  // a program started here gets the window's own environment, HERDR_APP_HOME with it
  const app = (what) => ["powershell", ["-NoProfile", "-Command", `& ($env:LOCALAPPDATA + '\\Programs\\dactyl\\app\\herdr-app.exe') ${what}`]];
  // powershell ends a quoted text at a curly quote too
  const quoted = `'${log.replace(/['\u2018-\u201b]/g, "$&$&")}'`;
  const read = `[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Content -Tail ${LOG_LINES} -Encoding UTF8 -LiteralPath ${quoted}`;
  return { status: app("status"), version: app("--version"), log: ["powershell", ["-NoProfile", "-Command", read]] };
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
