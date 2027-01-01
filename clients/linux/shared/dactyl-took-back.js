// what remove or restore of bring-over.py did, in words
const sessions = (n) => `${n} session${n === 1 ? "" : "s"}`;

export function tookBack(verb, said) {
  if (said.state === "failed") return { title: "Not undone", body: said.message, failed: true };
  if (verb === "restore") return { title: "Theme and settings restored", body: "" };
  return { title: `Removed ${sessions(said.removed)}`, body: said.kept ? `${said.kept} kept, something runs in ${said.kept === 1 ? "it" : "them"}` : "" };
}
