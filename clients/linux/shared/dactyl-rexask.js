// questions init.lua asks with rex.ui. compat/rex-lua/rexasks.py writes them and waits for the answer
import { run, appHome, setShared, readTextFile, writeTextFile } from "herdr";

export const ASKED = "dactyl.rex.ask";
const place = (id, end) => `${appHome()}/dactyl/asks/${id}${end}`;

export async function openAsk(id) {
  if (!/^[0-9a-f]+$/.test(id)) return;
  let spec = null;
  try { spec = JSON.parse(await readTextFile(place(id, ".json"))); } catch {}
  if (!spec) return;
  setShared(ASKED, { id, spec });
  run("mod.open", { name: "dactyl-rex-ask" });
  await writeTextFile(place(id, ".open.json"), "{}", null).catch(() => {});
}

export const stillAsked = (id) => readTextFile(place(id, ".json")).then((text) => text !== null, () => false);

export const answerAsk = (id, value) => writeTextFile(place(id, ".answer.json"), JSON.stringify(value), null).catch(() => {});
