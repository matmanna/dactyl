// a ctrl-click on a link in a terminal: the browser pane in that tab, else the system's browser
import { openInBrowser } from "./dactyl-web.js";

export async function handleLink({ link, source }) {
  if (link.kind !== "url") return "pass";
  return (await openInBrowser(link.url, { pane: source.pane ?? undefined })) ? "handled" : "pass";
}
