// osascript -l JavaScript ax.js <process> [word]: what is in the windows of a process. with a word, does the action or presses the button that has it
function run(argv) {
  const [name, word] = argv;
  const se = Application("System Events");
  const out = [];
  const get = (f) => { try { return f(); } catch (e) { return undefined; } };
  const p = se.processes.byName(name);
  if (!get(() => p.exists())) return `no process ${name}`;
  let done = null;
  const walk = (e, depth) => {
    if (done || depth > 14 || out.length > 200) return;
    const role = get(() => e.role());
    const acts = (get(() => e.actions()) || []).map((a) => ({ a, name: String(get(() => a.name())), about: String(get(() => a.description())) }));
    const texts = [get(() => e.name()), get(() => e.description()), get(() => e.value())].map(String);
    out.push(`${"  ".repeat(depth)}${role} ${get(() => e.subrole())} ${JSON.stringify(texts)} at ${get(() => e.position())} size ${get(() => e.size())} actions ${JSON.stringify(acts.map((a) => a.name + "/" + a.about))}`);
    if (word) {
      const hit = acts.find((a) => a.name.split("\n")[0].replace("Name:", "") === word || a.about === word);
      if (hit) { hit.a.perform(); done = `did ${hit.name} on ${role}`; return; }
      if (texts.slice(0, 2).includes(word) && acts.some((a) => a.name === "AXPress")) { acts.find((a) => a.name === "AXPress").a.perform(); done = `pressed ${role} ${word}`; return; }
    }
    for (const c of get(() => e.uiElements()) || []) walk(c, depth + 1);
  };
  const windows = get(() => p.windows()) || [];
  for (const w of windows) walk(w, 0);
  return `${name}: ${windows.length} windows\n${out.join("\n")}${word ? `\nresult: ${done}` : ""}`;
}
