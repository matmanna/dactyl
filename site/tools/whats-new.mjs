// run: node site/tools/whats-new.mjs [--check]
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const checking = process.argv.includes('--check');
const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const root = join(site, '..');
const releases = join(root, 'clients/linux/mods/dactyl-whats-new/releases');
const settings = join(root, 'clients/linux/shared/dactyl-open-settings.js');
const own = join(site, 'tools/whats-new.json');
const page = join(site, 'content/docs/whats-new.mdx');
const pictures = join(site, 'public/img/whats-new');
const github = 'https://github.com/matmanna/dactyl/releases';

const problems = [];
const read = (path) => JSON.parse(readFileSync(path, 'utf8'));
const { dates, older, pictures: extra } = read(own);
const inApp = readdirSync(releases).filter((name) => name !== 'next');
const versions = [...inApp, ...Object.keys(older).filter((v) => !inApp.includes(v))];

async function fetchDates() {
  const answer = await fetch('https://api.github.com/repos/matmanna/dactyl/releases?per_page=100', {
    headers: { accept: 'application/vnd.github+json' },
  });
  if (!answer.ok) throw new Error(`github answered ${answer.status}`);
  const published = Object.fromEntries((await answer.json()).map((r) => [r.tag_name.slice(1), r.published_at]));
  for (const v of versions) {
    if (published[v]) dates[v] = published[v];
    else if (!dates[v]) {
      dates[v] = `${new Date().toISOString().slice(0, 19)}Z`;
      console.log(`${v} is not on github yet: dated today. the next run takes github's date`);
    }
  }
}

const titles = new Map(
  [...(/SECTIONS = \[([\s\S]*?)\];/.exec(readFileSync(settings, 'utf8'))?.[1] ?? '').matchAll(/\["([^"]+)", "([^"]+)"/g)].map((m) => [m[1], m[2]]),
);
const settingPath = (s) => {
  if (!titles.has(s.section)) problems.push(`no settings section called ${s.section}`);
  return ['Settings', titles.get(s.section), s.label].filter(Boolean).join(' > ');
};

const text = (value) => value.trim().replace(/[\\`*_{}[\]<>~|&#]/g, '\\$&');
const slug = (value) => value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

function size(path) {
  const b = readFileSync(path);
  const kind = b.toString('latin1', 12, 16);
  if (kind === 'VP8X') return [b.readUIntLE(24, 3) + 1, b.readUIntLE(27, 3) + 1];
  if (kind === 'VP8 ') return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
  const bits = b.readUInt32LE(21);
  return [(bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1];
}

const named = new Set();

// the app may drop the pictures of earlier versions, so a copy without a source stays
function picture(version, name) {
  if (name.startsWith('/')) return { url: name, path: join(site, 'public', name) };
  const source = join(releases, version, name);
  const path = join(pictures, version, name);
  named.add(path);
  if (existsSync(source) && !(existsSync(path) && readFileSync(path).equals(readFileSync(source)))) {
    if (checking) problems.push(`${relative(root, path)} is not the app's`);
    else {
      mkdirSync(dirname(path), { recursive: true });
      copyFileSync(source, path);
    }
  }
  return { url: `/img/whats-new/${version}/${name}`, path };
}

function clip(version, h) {
  const p = h.still ? h : extra[version]?.[h.title];
  if (!p?.still) return [];
  if (!p.alt) problems.push(`${version}: "${h.title}" needs an alt that says what its picture shows`);
  const still = picture(version, p.still);
  const moving = p.clip && picture(version, p.clip);
  for (const file of [still, moving]) {
    if (file && !existsSync(file.path)) {
      problems.push(`${relative(root, file.path)} is missing`);
      return [];
    }
  }
  const [width, height] = size(still.path);
  const props = {
    title: h.title,
    alt: p.alt,
    still: still.url,
    ...(moving && { clip: moving.url, seconds: p.seconds }),
    width,
    height,
  };
  return [`<Clip ${Object.entries(props).map(([k, v]) => `${k}={${JSON.stringify(v)}}`).join(' ')} />`];
}

function section(version) {
  const notes = inApp.includes(version) ? read(join(releases, version, 'notes.json')) : older[version];
  const highlights = notes.highlights ?? [];
  const also = (notes.also ?? []).map((a) => (typeof a === 'string' ? { text: a } : a));
  return [
    `## ${version} [#${version}]`,
    `<Released version="${version}" date="${dates[version].slice(0, 10)}" />`,
    ...(notes.summary ? [text(notes.summary)] : []),
    ...highlights.flatMap((h) => [
      `### ${text(h.title)} [!toc] [#${version}-${slug(h.title)}]`,
      text(h.text),
      ...(h.setting ? [`Change it in ${text(settingPath(h.setting))}.`] : []),
      ...clip(version, h),
    ]),
    ...(highlights.length && also.length ? [`### Also in this release [!toc] [#${version}-also]`] : []),
    also.map((a) => `- ${text(a.text)}${a.setting ? ` (${text(settingPath(a.setting))})` : ''}`).join('\n'),
  ];
}

const run = 'run node site/tools/whats-new.mjs and commit what it changes';
if (!checking) await fetchDates();
const undated = versions.filter((v) => !dates[v]);
if (undated.length) {
  console.error(`the what's new page has no ${undated.join(', ')}: ${run}`);
  process.exit(1);
}

versions.sort((a, b) => dates[b].localeCompare(dates[a]));
const wanted = `${[
  `---\ntitle: what's new\ndescription: what changed in each version of Dactyl, newest first\n---`,
  '{/* made by site/tools/whats-new.mjs: change the notes in the app, not this page */}',
  ...versions.flatMap(section),
  `every release, with its files, is on [GitHub](${github}).`,
]
  .filter(Boolean)
  .join('\n\n')}\n`;

if (checking && (!existsSync(page) || readFileSync(page, 'utf8') !== wanted)) problems.push(`${relative(root, page)} is out of date`);
for (const entry of readdirSync(pictures, { recursive: true, withFileTypes: true })) {
  const path = join(entry.parentPath, entry.name);
  if (!entry.isFile() || named.has(path)) continue;
  if (checking) problems.push(`${relative(root, path)} is not used`);
  else rmSync(path);
}
if (problems.length) {
  console.error([...problems, ...(checking ? [run] : [])].join('\n'));
  process.exit(1);
}
if (!checking) {
  const sorted = Object.fromEntries(versions.map((v) => [v, dates[v]]));
  writeFileSync(own, `${JSON.stringify({ dates: sorted, pictures: extra, older }, null, 2)}\n`);
  writeFileSync(page, wanted);
}
console.log(`what's new: ${versions.length} versions, newest ${versions[0]}`);
