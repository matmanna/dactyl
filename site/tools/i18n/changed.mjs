#!/usr/bin/env node
// prints as json what each translation still needs: tools/i18n/changed.mjs [language]...
import { diff, recordOf, split } from '../../src/lib/blocks.mjs';
import { config, json, read, recordPath, target } from './files.mjs';

const { languages, files } = config();
const wanted = process.argv.slice(2);
const unknown = wanted.filter((lang) => !languages.includes(lang));
if (unknown.length) {
  console.error(`no language called ${unknown.join(', ')}`);
  process.exit(2);
}

export function pending(lang, file) {
  const path = target(file, lang);
  const english = read(file.source);
  const text = read(path);
  const recorded = (text !== undefined && json(recordPath(lang), {})[file.source]) || undefined;
  const source = split(file.source, english).blocks;
  const now = recordOf(file.source, english);
  const translated = recorded ? split(path, text).blocks : [];
  const out = { lang, file: file.source, translationFile: path, changed: [], new: [], removed: [] };
  const entry = (block) => ({ key: block.key, hash: Array.isArray(now) ? now[Number(block.key)] : now[block.key], english: block.text });

  if (file.source.endsWith('.json')) {
    for (const block of source) {
      const previous = translated.find((b) => b.key === block.key)?.text;
      if (!recorded || !(block.key in recorded)) out.new.push({ ...entry(block), translation: '' });
      else if (recorded[block.key] !== now[block.key]) out.changed.push({ ...entry(block), previous, translation: '' });
    }
    for (const block of translated) if (!(block.key in now)) out.removed.push({ key: block.key, previous: block.text });
    return out;
  }

  if (recorded && translated.length !== recorded.length) throw new Error(`${path} and its record differ in length: run check.mjs`);
  const { steps, removed } = diff(recorded ?? [], now);
  steps.forEach((step, i) => {
    if (step.state === 'new') out.new.push({ ...entry(source[i]), translation: '' });
    if (step.state === 'changed') out.changed.push({ ...entry(source[i]), previous: translated[step.from].text, translation: '' });
  });
  for (const from of removed) {
    if (!steps.some((s) => s.from === from)) out.removed.push({ key: String(from), previous: translated[from].text });
  }
  return out;
}

const list = (wanted.length ? wanted : languages).flatMap((lang) =>
  files.map((file) => pending(lang, file)).filter((p) => p.changed.length || p.new.length || p.removed.length),
);
console.log(JSON.stringify(list, null, 2));
