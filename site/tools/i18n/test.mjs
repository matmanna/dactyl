import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { diff, splitMarkdown } from '../../src/lib/blocks.mjs';
import { compare, slug } from './compare.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const ENGLISH = `---
title: home
---

## what you need

- run \`dactyl update\` on macos 12
- see [the setups](/setups#a-phone)

\`\`\`sh
curl -fsSL https://get.dactyl.fly | sh

echo done
\`\`\`

Herdr keeps 3 things.
`;
const SPANISH = `---
title: inicio
---

## qué necesitas

- ejecuta \`dactyl update\` en macos 12
- mira [las configuraciones](/setups#a-phone)

\`\`\`sh
curl -fsSL https://get.dactyl.fly | sh

echo done
\`\`\`

Herdr guarda 3 cosas.
`;

function project(t, english = ENGLISH) {
  const root = mkdtempSync(join(tmpdir(), 'i18n-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const write = (path, text) => {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  };
  write(
    'site/i18n/config.json',
    JSON.stringify({
      languages: ['es'],
      files: [
        { source: 'a.mdx', translation: 'a.{lang}.mdx' },
        { source: 'ui.json', translation: 'ui.{lang}.json' },
      ],
    }),
  );
  write('site/i18n/glossary.json', JSON.stringify({ keep: ['Herdr'] }));
  write('a.mdx', english);
  write('ui.json', JSON.stringify({ search: 'Search', count: '{n} pages' }));
  const env = { ...process.env, I18N_ROOT: root };
  return {
    write,
    read: (path) => readFileSync(join(root, path), 'utf8'),
    run: (script, args = [], input) => spawnSync(process.execPath, [join(here, script), ...args], { env, input, encoding: 'utf8' }),
    pending: () => JSON.parse(execFileSync(process.execPath, [join(here, 'changed.mjs')], { env, encoding: 'utf8' })),
  };
}

function translated(t) {
  const p = project(t);
  p.write('a.es.mdx', SPANISH.replace('## qué necesitas', '## qué necesitas [#what-you-need]'));
  p.write('ui.es.json', JSON.stringify({ search: 'Buscar', count: '{n} páginas' }));
  assert.equal(p.run('apply.mjs', ['--adopt', 'es']).stderr, '');
  return p;
}

test('blocks join back into the file, and a fence with a blank line stays whole', () => {
  const { lead, blocks } = splitMarkdown(ENGLISH);
  assert.equal(lead + blocks.map((b) => b.text + b.sep).join(''), ENGLISH);
  assert.equal(blocks.length, 5);
  assert.match(blocks[3].text, /echo done\n```$/);
});

test('a moved block keeps its translation and only the edited one is changed', () => {
  const { steps, removed } = diff(['a', 'b', 'c', 'd'], ['d', 'a', 'x', 'c']);
  assert.deepEqual(steps.map((s) => [s.state, s.from]), [['same', 3], ['same', 0], ['changed', 1], ['same', 2]]);
  assert.deepEqual(removed, []);
});

test('the slug is the one the site gives an english heading', () => {
  assert.equal(slug('## 1. make yourself at home'), '1-make-yourself-at-home');
});

test('the comparison finds what a translation lost', () => {
  const check = (en, tr) => compare(en, tr, { file: 'a.mdx', keep: ['Herdr'] }).join('; ');
  assert.equal(check('run `a` [x](/y) 12 times', '12 veces `a` [z](/y)'), '');
  assert.match(check('run `dactyl update`', 'ejecuta `dactyl actualizar`'), /code:/);
  assert.match(check('[x](/setups)', '[x](/ajustes)'), /links:/);
  assert.match(check('macos 12', 'macos 13'), /numbers:/);
  assert.match(check('<Keys>ctrl-k</Keys>', '<Keys>ctrl-j</Keys>'), /literal:/);
  assert.match(check('<Accordion id="a" title="b">', '<Accordion id="c" title="d">'), /tags:/);
  assert.match(check('```sh\nls\n```', '```sh\ndir\n```'), /code block/);
  assert.match(check('## install', '## instalar'), /anchor/);
  assert.match(check('- a\n- b', '- a b'), /list items/);
  assert.match(check('from Herdr', 'desde otro'), /lost the name/);
  assert.match(check('Hack Club', 'Hackclub'), /Hack Club/);
});

test('a good translation passes the check', (t) => {
  const p = translated(t);
  const found = p.run('check.mjs');
  assert.equal(found.status, 0, found.stderr);
  assert.match(found.stdout, /0 failures, 0 outdated/);
  assert.deepEqual(p.pending(), []);
});

test('an english edit is listed as outdated and does not fail', (t) => {
  const p = translated(t);
  p.write('a.mdx', ENGLISH.replace('3 things', '4 things'));
  const found = p.run('check.mjs');
  assert.equal(found.status, 0, found.stderr);
  assert.match(found.stdout, /outdated  a\.es\.mdx: 1 block behind a\.mdx/);
});

test('a missing or malformed record fails', (t) => {
  const p = translated(t);
  const record = JSON.parse(p.read('site/i18n/record/es.json'));
  for (const bad of [undefined, 'x', ['zz'], record['a.mdx'].slice(1)]) {
    p.write('site/i18n/record/es.json', JSON.stringify({ ...record, 'a.mdx': bad }));
    assert.equal(p.run('check.mjs').status, 1, JSON.stringify(bad));
  }
  p.write('site/i18n/record/es.json', '{');
  assert.equal(p.run('check.mjs').status, 1);
});

test('changed, new and removed blocks come out, and go back in without touching the rest', (t) => {
  const p = translated(t);
  const corrected = p.read('a.es.mdx').replace('Herdr guarda 3 cosas.', 'Herdr conserva 3 cosas.');
  p.write('a.es.mdx', corrected);
  p.write('a.mdx', ENGLISH.replace('macos 12', 'macos 13').replace('## what you need', 'an added line.\n\n## what you need'));
  p.write('ui.json', JSON.stringify({ search: 'Search', next: 'Next' }));
  const list = p.pending();
  const [page, ui] = list;
  assert.deepEqual([page.changed.length, page.new.length, page.removed.length], [1, 1, 0]);
  assert.deepEqual([ui.changed.length, ui.new.length, ui.removed.length], [0, 1, 1]);
  assert.match(page.changed[0].previous, /macos 12/);

  page.new[0].translation = 'una línea añadida.';
  page.changed[0].translation = page.changed[0].previous.replace('macos 12', 'macos 13');
  ui.new[0].translation = 'Siguiente';
  const done = p.run('apply.mjs', ['-'], JSON.stringify(list));
  assert.equal(done.status, 0, done.stderr);
  const now = p.read('a.es.mdx');
  assert.equal(now, corrected.replace('macos 12', 'macos 13').replace('## qué', 'una línea añadida.\n\n## qué'));
  assert.deepEqual(JSON.parse(p.read('ui.es.json')), { search: 'Buscar', next: 'Siguiente' });
  assert.deepEqual(p.pending(), []);
  assert.match(p.run('check.mjs').stdout, /0 failures, 0 outdated/);
});

test('a bad translation is refused and nothing is written', (t) => {
  const p = translated(t);
  p.write('a.mdx', ENGLISH.replace('3 things', '4 things'));
  const before = [p.read('a.es.mdx'), p.read('site/i18n/record/es.json')];
  const list = p.pending();
  list[0].changed[0].translation = 'Herdr guarda 5 cosas.';
  const done = p.run('apply.mjs', ['-'], JSON.stringify(list));
  assert.equal(done.status, 1);
  assert.match(done.stderr, /numbers/);
  assert.deepEqual([p.read('a.es.mdx'), p.read('site/i18n/record/es.json')], before);
});

test('a first translation is written from nothing, with the english anchors', (t) => {
  const p = project(t);
  const list = p.pending();
  const say = ['---\ntitle: inicio\n---', '## qué necesitas', null, null, 'Herdr guarda 3 cosas.'];
  for (const block of list[0].new) block.translation = say[Number(block.key)] ?? block.english.replace('see', 'mira');
  for (const block of list[1].new) block.translation = block.english;
  const done = p.run('apply.mjs', ['-'], JSON.stringify(list));
  assert.equal(done.status, 0, done.stderr);
  assert.match(p.read('a.es.mdx'), /^## qué necesitas \[#what-you-need\]$/m);
  assert.equal(p.run('check.mjs').status, 0);
});
