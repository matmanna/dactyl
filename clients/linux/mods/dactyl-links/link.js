// a ctrl-click on a link in a terminal: a pane or the system's browser, as the links setting says
import { openInBrowser } from "./dactyl-web.js";

export async function handleLink({ link, source }) {
  if (link.kind !== "url") return "pass";
  return (await openInBrowser(link.url, { pane: source.pane ?? undefined })) ? "handled" : "pass";
}
