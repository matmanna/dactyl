#!/usr/bin/env node
// writes translated blocks back and records them: tools/i18n/apply.mjs filled.json
// the input is what changed.mjs prints, with every "translation" filled in. nothing is written unless all of it passes
// tools/i18n/apply.mjs --adopt language [file]... records translations written by hand
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { diff, recordOf, split } from '../../src/lib/blocks.mjs';
import { compare, kind, slug } from './compare.mjs';
import { at, config, json, keep, read, recordPath, target } from './files.mjs';

const { languages, files } = config();
const names = keep();
const problems = [];
const writes = new Map();
const records = new Map();

const record = (lang) => {
  if (!records.has(lang)) records.set(lang, json(recordPath(lang), {}));
  return records.get(lang);
};

function known(lang, source) {
  const file = files.find((f) => f.source === source);
  if (!languages.includes(lang) || !file) throw new Error(`not a translation: ${lang} ${source}`);
  return file;
}

function judge(path, file, english, translation) {
  for (const problem of compare(english, translation, { file: file.source, keep: names }))
    problems.push(`${path} (${JSON.stringify(english.slice(0, 50))}): ${problem}`);
}

// an english heading's anchor, so that the translated one keeps it
function anchored(file, english, translation) {
  if (!file.source.endsWith('.mdx') || !kind(english).startsWith('heading') || /\[#[^\]]+\]\s*$/.test(translation)) return translation;
  return `${translation.trimEnd()} [#${/\[#([^\]]+)\]\s*$/.exec(english)?.[1] ?? slug(english)}]`;
}

function apply({ lang, file: name, changed = [], new: added = [] }) {
  const file = known(lang, name);
  const path = target(file, lang);
  const english = read(file.source);
  const source = split(file.source, english);
  const now = recordOf(file.source, english);
  const text = read(path);
  const recorded = text === undefined ? undefined : record(lang)[file.source];
  const translated = recorded ? split(path, text).blocks : [];
  if (Array.isArray(recorded) && translated.length !== recorded.length)
    throw new Error(`${path} and its record differ in length: run check.mjs`);
  const given = new Map([...changed, ...added].map((b) => [b.hash, b.translation]));
  const fresh = (block, wanted) => {
    const found = given.get(wanted);
    if (!found?.trim()) {
      problems.push(`${path}: no translation for ${JSON.stringify(block.text.slice(0, 50))}`);
      return block.text;
    }
    const result = anchored(file, block.text, found.replace(/\n+$/, ''));
    judge(path, file, block.text, result);
    return result;
  };

  if (file.source.endsWith('.json')) {
    const out = Object.fromEntries(
      source.blocks.map((block) => {
        const old = translated.find((b) => b.key === block.key);
        const keeps = old && recorded[block.key] === now[block.key] && !given.has(now[block.key]);
        return [block.key, keeps ? old.text : fresh(block, now[block.key])];
      }),
    );
    writes.set(path, `${JSON.stringify(out, null, 2)}\n`);
  } else {
    const { steps } = diff(recorded ?? [], now);
    const blocks = source.blocks.map((block, i) =>
      steps[i].state === 'same' ? translated[steps[i].from].text : fresh(block, now[i]),
    );
    writes.set(path, source.lead + blocks.map((b, i) => b + source.blocks[i].sep).join(''));
  }
  record(lang)[file.source] = now;
}

function adopt(lang, sources) {
  for (const name of sources.length ? sources : files.map((f) => f.source)) {
    const file = known(lang, name);
    const path = target(file, lang);
    const english = split(file.source, read(file.source)).blocks;
    const translated = split(path, read(path) ?? '').blocks;
    if (english.length !== translated.length) {
      problems.push(`${path}: ${translated.length} blocks, ${file.source} has ${english.length}`);
      continue;
    }
    english.forEach((block, i) => {
      const other = file.source.endsWith('.json') ? translated.find((b) => b.key === block.key) : translated[i];
      judge(path, file, block.text, other?.text ?? '');
    });
    record(lang)[file.source] = recordOf(file.source, read(file.source));
  }
}

const args = process.argv.slice(2);
if (args[0] === '--adopt' && args[1]) adopt(args[1], args.slice(2));
else if (args.length === 1) JSON.parse(readFileSync(args[0] === '-' ? 0 : args[0], 'utf8')).forEach(apply);
else {
  console.error('usage: apply.mjs filled.json | apply.mjs --adopt language [file]...');
  process.exit(2);
}

if (problems.length) {
  for (const line of problems) console.error(`FAIL  ${line}`);
  console.error('nothing written');
  process.exit(1);
}
for (const [path, text] of writes) {
  mkdirSync(dirname(at(path)), { recursive: true });
  writeFileSync(at(path), text);
  console.log(`wrote ${path}`);
}
for (const [lang, value] of records) {
  mkdirSync(dirname(at(recordPath(lang))), { recursive: true });
  writeFileSync(at(recordPath(lang)), `${JSON.stringify(value, null, 2)}\n`);
  console.log(`recorded ${recordPath(lang)}`);
}
