// what remove or restore of bring-over.py did, in words
export const sessions = (n) => `${n} session${n === 1 ? "" : "s"}`;

export function stayed(said) {
  return [said.used && `${said.used} kept: typed in or running something`, said.changed && `${said.changed} kept: changed since`,
    said.unknown && `${said.unknown} kept: could not tell if used`].filter(Boolean).join(". ");
}

export function tookBack(verb, said) {
  if (said.state === "failed") return { title: "Not undone", body: said.message, failed: true };
  if (verb === "remove") return { title: said.removed ? `Removed ${sessions(said.removed)}` : "Nothing removed", body: stayed(said) };
  return { title: said.restored ? "Theme and settings restored" : "Nothing restored",
    body: [said.kept?.length && `Kept what you changed since: ${said.kept.join(", ")}`,
      said.unread?.length && `Left alone, could not be read: ${said.unread.join(", ")}`].filter(Boolean).join(". ") };
}
