// our own rename dialog: the window app's calls a session a space
import { run, spaces, focused, setShared } from "herdr";

export function askRename(id) {
  const list = spaces();
  const want = id ?? focused()?.space;
  const session = list.find((s) => s.id === want) ?? (id ? null : list.find((s) => s.active));
  if (!session) return;
  setShared("dactyl.confirm", {
    title: "Rename session", label: "Save", value: session.name ?? "", hint: "Empty: named after its folder",
    command: "space.rename", args: { id: session.id }, at: Date.now(),
  });
  run("mod.open", { name: "dactyl-confirm" });
}
