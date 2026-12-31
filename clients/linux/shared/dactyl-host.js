// what the window asks of the computer it runs on. windows has no env, sh, ls or ps, and is asked for the same in its own way
import { exec, home, readTextFile } from "herdr";
import * as fs from "fs/promises";
import { windowsPath, native, joinPath, parseLs, parseDir } from "./dactyl-paths.js";

// a command for another machine (on) runs as on linux, and so does one in wsl, where the home folder is a linux one
export const onWindows = (on) => !on && windowsPath(home());

// cmd looks in the folder it is started in first, so a program is called by its full path here. dir and echo are its own.
// /a-s leaves out what windows hides from everyone, such as $Recycle.Bin and pagefile.sys
const DIR = "%SystemRoot%\\System32\\chcp.com 65001>nul&dir /b /on /ad-s&echo /&dir /b /on /a-d-s";

export async function listFolder(path, on) {
  if (!onWindows(on)) return parseLs((await exec("ls", ["-1Ap", "--", path], { on, timeout: 5000 })).stdout);
  const cwd = native(path);
  // cmd goes to the windows folder when it is started in a network one
  if (cwd.startsWith("\\\\")) return [];
  // cmd would act on a & or % in a path among its words, so it is started in the folder
  return parseDir((await exec("cmd", ["/d", "/s", "/c", DIR], { cwd, timeout: 5000 })).stdout);
}

const SKIPPED = new Set([".git", "node_modules"]);
const DEPTH = 4;
const AT_ONCE = 16;

// the paths below a folder with / in them, the nearest first. a mod can read folders by itself only inside the home folder
export async function filesBelow(root, max) {
  const read = async (at) => {
    try {
      return (await fs.readdir(at ? joinPath(root, at) : root, { withFileTypes: true })).map((x) => ({ name: x.name, dir: x.isDirectory() }));
    } catch {
      return at ? [] : listFolder(root);
    }
  };
  const out = [];
  let level = [""];
  for (let depth = 0; depth < DEPTH && level.length; depth++) {
    const next = [];
    for (let i = 0; i < level.length && out.length < max; i += AT_ONCE) {
      const some = level.slice(i, i + AT_ONCE);
      const lists = await Promise.all(some.map(read));
      lists.forEach((list, k) => {
        for (const { name, dir } of list) {
          if (SKIPPED.has(name)) continue;
          const path = some[k] ? `${some[k]}/${name}` : name;
          out.push(path);
          if (dir) next.push(path);
        }
      });
    }
    level = next;
  }
  return out.slice(0, max);
}

// "file", "folder", null for nothing there, "unknown" when it cannot be read. told by how reading it as text goes
export async function kindOf(path) {
  try {
    return (await readTextFile(path)) === null ? null : "file";
  } catch (e) {
    const said = String(e?.message ?? e);
    if (/Not a regular file/i.test(said)) return "folder";
    return /1 MiB|UTF-8/i.test(said) ? "file" : "unknown";
  }
}

export async function programName(pid) {
  if (!onWindows()) return (await exec("ps", ["-p", String(pid), "-o", "comm="], { timeout: 5000 })).stdout.trim();
  const listed = (await exec("tasklist", ["/fi", `PID eq ${pid}`, "/fo", "csv", "/nh"], { timeout: 5000 })).stdout;
  return /^"([^"]+)\.exe",/im.exec(listed)?.[1] ?? "";
}
