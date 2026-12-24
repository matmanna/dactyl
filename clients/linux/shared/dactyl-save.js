import { readTextFile, writeTextFile } from "herdr";

// writeTextFile refuses a stale snapshot, so read again and retry
export async function editJson(path, change) {
  let failed;
  for (let attempt = 0; attempt < 3; attempt++) {
    const before = await readTextFile(path);
    let data = null;
    if (before !== null) {
      try { data = JSON.parse(before); } catch { throw new Error(`${path.split("/").pop()} has errors, so nothing was saved`); }
    }
    const next = change(data);
    try {
      return await writeTextFile(path, JSON.stringify(next, null, 2) + "\n", before);
    } catch (e) {
      failed = e;
    }
  }
  throw failed;
}
