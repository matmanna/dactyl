// run: node clients/linux/tools/test-go.mjs
// lists real folders for "insert path" with the mod's own command
import { readFileSync, writeFileSync, readdirSync, mkdirSync, mkdtempSync, chmodSync, rmSync, existsSync, utimesSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";

const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "go-"));
const mod = join(out, "mod");
writeFileSync(join(out, "gitconfig"), "");
process.env.GIT_CONFIG_GLOBAL = process.env.GIT_CONFIG_SYSTEM = join(out, "gitconfig");
mkdirSync(mod);
writeFileSync(join(mod, "package.json"), '{"type":"module"}');
const copy = (from, to) => writeFileSync(join(mod, to), readFileSync(from, "utf8").replace(/from "(herdr|gpui-kit|gpui-base)"/g, 'from "./host.js"'));
for (const f of readdirSync(`${here}shared`)) copy(`${here}shared/${f}`, f);
for (const f of ["main.js", "paths.js"]) copy(`${here}mods/dactyl-go/${f}`, f);
writeFileSync(join(mod, "host.js"), `
import { spawnSync } from "node:child_process";
export const div = () => null, h_flex = div, v_flex = div, svg = div;
export class View {}
export const Input = {}, InputState = {}, Popup = {};
export const calls = [];
export const exec = async (command, args, { cwd, on } = {}) => {
  const r = spawnSync(command, args, { cwd, encoding: "utf8", maxBuffer: 1 << 28, env: { ...process.env, GIT_CEILING_DIRECTORIES: ${JSON.stringify(out)} } });
  if (r.error) throw r.error;
  calls.push({ command, on, lines: r.stdout.split("\\n").length - 1 });
  return { code: r.status, stdout: r.stdout, stderr: r.stderr };
};
export const theme = () => ({}), home = () => "/h", appHome = home, readTextFile = async () => null, writeTextFile = async () => {}, settings = () => ({}), focused = () => null, checking = () => true;
export const panes = () => [], spaces = () => [], terminals = () => [], machines = () => [], closeOverlay = () => {}, props = () => ({}), hc = async () => {}, notify = () => {};
export const layoutOptions = () => ({ reduce_motion: "on" }), shared = () => null, setShared = () => {}, window = () => null, keys = {}, layout = {}, run = () => {};
`);

const Go = (await import(join(mod, "main.js"))).default;
const { calls } = await import(join(mod, "host.js"));
let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };

const folder = (name, files) => {
  const dir = join(out, name);
  mkdirSync(dir);
  for (const f of files) {
    mkdirSync(join(dir, f, ".."), { recursive: true });
    writeFileSync(join(dir, f), "");
  }
  return dir;
};
const list = async (cwd, machine = null) => {
  calls.length = 0;
  const view = new Go();
  Object.assign(view, { kind: "path", cwd, machine, base: [] });
  await view.load();
  return view.base.map((e) => e.path);
};
const all = (cwd) => spawnSync("find", [".", "-maxdepth", "4", "(", "-name", ".git", "-o", "-name", "node_modules", ")", "-prune", "-o", "-print"], { cwd, encoding: "utf8", maxBuffer: 1 << 28 })
  .stdout.split("\n").filter((p) => p && p !== ".").map((p) => p.slice(2));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const small = folder("small", ["a b.txt", "it's $(x).txt", "sub/deep/er/still/five.txt", "sub/node_modules/no.js", "sub/.git/no"]);
let got = await list(small);
check("a small folder is listed whole", same(got, all(small)) && got.includes("a b.txt") && got.includes("it's $(x).txt"));
check("without .git, node_modules or a fifth level", got.includes("sub/deep/er/still") && !got.some((p) => /no$|no\.js$|five/.test(p)));

const big = folder("big", Array.from({ length: 9000 }, (_, i) => `d${i % 30}/file ${i}.txt`));
got = await list(big);
check("a big folder gives the first 5000 entries of find, in its order", got.length === 5000 && same(got, all(big).slice(0, 5000)));
check("and reads no more than those", calls.at(-1).lines === 5001);
await list(big, "box");
check("on another machine it runs there", calls.at(-1).on === "box");

const edge = folder("edge", Array.from({ length: 5000 }, (_, i) => `${i}`));
check("exactly 5000 entries are all kept", (await list(edge)).length === 5000);
check("an empty folder has none", (await list(folder("empty", []))).length === 0);

// git calls from the window ignore programs named in a folder's own config
{
  const repo = folder("repo", ["one.txt", "two.txt"]);
  const at = (...args) => spawnSync("git", args, { cwd: repo, encoding: "utf8" });
  const ran = join(out, "ran");
  const program = join(out, "program.sh");
  writeFileSync(program, `#!/bin/sh\necho >>"${ran}"\n`);
  chmodSync(program, 0o755);
  at("init", "-q");
  at("add", "one.txt");
  mkdirSync(join(repo, ".git/hooks"), { recursive: true });
  writeFileSync(join(repo, ".git/hooks/post-index-change"), readFileSync(program), { mode: 0o755 });
  at("config", "core.fsmonitor", program);
  const started = (call) => { rmSync(ran, { force: true }); utimesSync(join(repo, "one.txt"), new Date(), new Date(Date.now() - 5000)); const r = call(); return [existsSync(ran), r]; };
  check("plain git starts the program", started(() => at("status", "--porcelain"))[0]);
  const { git } = await import(join(mod, "dactyl-git.js"));
  for (const args of [["status", "--porcelain"], ["ls-files", "--cached", "--others"], ["worktree", "list", "--porcelain"], ["for-each-ref"]]) {
    const [seen, r] = started(() => git(args, { cwd: repo }));
    check(`the window's git ${args[0]} does not`, (await r).code === 0 && !seen);
  }
  const [seen, names] = started(() => list(repo));
  check("nor does insert path, which lists the repository", same((await names).sort(), ["one.txt", "two.txt"]) && !seen);
  writeFileSync(join(repo, "caf\u00e9 \"two\".txt"), "");
  check("a name with other letters or quotes is itself", (await list(repo)).includes("caf\u00e9 \"two\".txt"));
  const direct = [...readdirSync(`${here}shared`).filter((f) => f !== "dactyl-git.js").map((f) => `shared/${f}`), ...readdirSync(`${here}mods`).flatMap((m) => readdirSync(`${here}mods/${m}`).map((f) => `mods/${m}/${f}`))]
    .filter((f) => f.endsWith(".js") && /exec\("git"/.test(readFileSync(here + f, "utf8")));
  check("every mod goes through that one helper", direct.length === 0);
}

const shut = folder("shut", ["closed/x", "open/y"]);
chmodSync(join(shut, "closed"), 0);
got = await list(shut);
check("a folder that cannot be read does not hide the rest", got.includes("closed") && got.includes("open/y"));
chmodSync(join(shut, "closed"), 0o755);

rmSync(out, { recursive: true, force: true });
process.exit(bad ? 1 : 0);
