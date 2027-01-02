#!/usr/bin/env node
// fails on a translation without a good record or one that lost a command, link or number. outdated ones are only listed
import { diff, recordOf, split } from '../../src/lib/blocks.mjs';
import { compare } from './compare.mjs';
import { config, json, keep, read, recordPath, target } from './files.mjs';

const HASH = /^[0-9a-f]{16}$/;
const failures = [];
const stale = [];
const names = keep();
const { languages, files } = config();

for (const lang of languages) {
  let record;
  try {
    record = json(recordPath(lang));
  } catch (error) {
    failures.push(`${recordPath(lang)}: ${error.message}`);
    continue;
  }
  if (!record) {
    failures.push(`${recordPath(lang)}: missing`);
    continue;
  }
  for (const file of files) {
    const path = target(file, lang);
    const english = read(file.source);
    const text = read(path);
    const recorded = record[file.source];
    const fail = (what) => failures.push(`${path}: ${what}`);
    if (text === undefined) {
      fail('missing');
      continue;
    }
    if (recorded === undefined) {
      fail(`no record in ${recordPath(lang)}`);
      continue;
    }
    const keyed = file.source.endsWith('.json');
    const values = recorded && typeof recorded === 'object' ? Object.values(recorded) : [];
    if (Array.isArray(recorded) === keyed || !values.length || !values.every((h) => HASH.test(h))) {
      fail(`malformed record in ${recordPath(lang)}`);
      continue;
    }
    let translated;
    try {
      translated = split(path, text).blocks;
    } catch (error) {
      fail(error.message);
      continue;
    }
    const source = split(file.source, english).blocks;
    const now = recordOf(file.source, english);
    let pairs;
    let behind;
    if (keyed) {
      const keys = translated.map((b) => b.key);
      if (keys.slice().sort().join() !== Object.keys(recorded).sort().join()) {
        fail('its keys are not the recorded ones');
        continue;
      }
      pairs = translated.flatMap((b) => {
        const en = source.find((s) => s.key === b.key);
        return en && now[b.key] === recorded[b.key] ? [[en, b]] : [];
      });
      behind = source.length - pairs.length + translated.filter((b) => !(b.key in now)).length;
    } else {
      if (translated.length !== recorded.length) {
        fail(`has ${translated.length} blocks, the record has ${recorded.length}. a blank line added or removed?`);
        continue;
      }
      const { steps, removed } = diff(recorded, now);
      pairs = steps.flatMap((step, i) => (step.state === 'same' ? [[source[i], translated[step.from]]] : []));
      behind = steps.length - pairs.length + removed.length;
    }
    for (const [en, tr] of pairs)
      for (const problem of compare(en.text, tr.text, { file: file.source, keep: names }))
        fail(`block ${tr.key} (${JSON.stringify(en.text.slice(0, 50))}): ${problem}`);
    if (behind) stale.push(`${path}: ${behind} block${behind > 1 ? 's' : ''} behind ${file.source}`);
  }
}

for (const line of stale) console.log(`outdated  ${line}`);
for (const line of failures) console.error(`FAIL  ${line}`);
console.log(`translations: ${failures.length} failures, ${stale.length} outdated`);
process.exitCode = failures.length ? 1 : 0;
