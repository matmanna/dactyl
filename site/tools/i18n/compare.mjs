const TRANSLATED = new Set(['title', 'alt', 'aria-label', 'label']);

const all = (text, re, pick = (m) => m[1] ?? m[0]) => [...text.matchAll(re)].map(pick);

/** @param {string} text */
export function parts(text) {
  const fences = all(text, /^[ \t]*(```|~~~)[\s\S]*?^[ \t]*\1[ \t]*$/gm, (m) => m[0]);
  let rest = text.replace(/^[ \t]*(```|~~~)[\s\S]*?^[ \t]*\1[ \t]*$/gm, '');
  const code = all(rest, /`([^`\n]+)`/g);
  rest = rest.replace(/`[^`\n]+`/g, ' ');
  const literal = all(rest, /<(Keys|code|S)\b[^>]*>([^<]*)<\/\1>/g, (m) => `${m[1]}:${m[2]}`);
  rest = rest.replace(/<(Keys|code|S)\b([^>]*)>[^<]*<\/\1>/g, '<$1$2></$1>');
  const links = all(rest, /\]\(([^)\s]+)[^)]*\)/g);
  rest = rest.replace(/\]\([^)]*\)/g, '] ');
  const tags = all(rest, /<\/?[A-Za-z][^<>]*>/g, (m) => {
    const name = /^<\/?[A-Za-z][\w.-]*/.exec(m[0])[0];
    const attributes = all(m[0].slice(name.length), /([\w-]+)(?:=("[^"]*"|'[^']*'|\{[^}]*\}))?/g, (a) =>
      TRANSLATED.has(a[1]) ? a[1] : a[0],
    );
    return [name, ...attributes.sort()].join(' ');
  });
  let words = rest.replace(/<\/?[A-Za-z][^<>]*>/g, ' ').replace(/\[#[^\]]*\]/g, '');
  links.push(...all(words, /https?:\/\/[A-Za-z0-9._~:/?#@!$&*+,;=%-]+/g));
  words = words.replace(/https?:\/\/[A-Za-z0-9._~:/?#@!$&*+,;=%-]+/g, ' ');
  const alts = all(text, /\b(?:alt|title|label)="([^"]*)"/g).join(' ');
  return { fences, code, literal, links, tags, numbers: all(`${words} ${alts}`, /\d+(?:[.,]\d+)*/g), words: `${words} ${alts}` };
}

export function kind(text) {
  if (text.startsWith('---\n')) return 'frontmatter';
  const heading = /^(#{1,6}) /.exec(text);
  if (heading) return `heading ${heading[1].length}`;
  if (/^\s*(```|~~~)/.test(text)) return 'code';
  if (text.startsWith('|')) return 'table';
  if (/^\s*([-*]|\d+\.) /.test(text)) return 'list';
  if (text.startsWith('<')) return 'html';
  return 'text';
}

const items = (text) => all(text, /^([ \t]*)([-*]|\d+\.) /gm, (m) => `${m[1].length}${/\d/.test(m[2]) ? '.' : '-'}`).join();
const rows = (text) => text.split('\n').filter((l) => l.startsWith('|')).map((l) => l.split(/(?<!\\)\|/).length).join();
const keys = (text) => all(text, /^([\w-]+):/gm).join();

// the id github and fumadocs give a heading
export const slug = (heading) =>
  heading
    .replace(/^#+ /, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/<[^>]*>|`/g, '')
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}\p{Pc}\- ]/gu, '')
    .replace(/ /g, '-');

const differ = (a, b) => {
  const count = new Map();
  for (const x of a) count.set(x, (count.get(x) ?? 0) + 1);
  for (const x of b) count.set(x, (count.get(x) ?? 0) - 1);
  const missing = [...count].filter(([, n]) => n > 0).map(([x]) => x);
  const added = [...count].filter(([, n]) => n < 0).map(([x]) => x);
  return missing.length || added.length ? `missing ${JSON.stringify(missing)}, added ${JSON.stringify(added)}` : '';
};

/**
 * what a translation of one block lost or made up
 * @param {string} english
 * @param {string} translation
 * @param {{ file: string, keep: string[] }} options
 */
export function compare(english, translation, { file, keep }) {
  const problems = [];
  if (!translation.trim()) return english.trim() ? ['empty'] : [];
  const markdown = !file.endsWith('.json');
  if (markdown && kind(english) !== kind(translation)) problems.push(`is a ${kind(translation)} block, english is a ${kind(english)} block`);
  if (markdown && /\n[ \t]*\n/.test(translation) && !/\n[ \t]*\n/.test(english)) problems.push('has a blank line in it');
  const a = parts(english);
  const b = parts(translation);
  for (const name of ['code', 'literal', 'links', 'tags', 'numbers']) {
    const found = differ(a[name], b[name]);
    if (found) problems.push(`${name}: ${found}`);
  }
  if (a.fences.join('\n') !== b.fences.join('\n')) problems.push('code block changed');
  const holes = differ(all(english, /\{\w+\}/g), all(translation, /\{\w+\}/g));
  if (holes) problems.push(`placeholders: ${holes}`);
  if (markdown) {
    if (items(english) !== items(translation)) problems.push('list items differ');
    if (rows(english) !== rows(translation)) problems.push('table rows or cells differ');
    if (kind(english) === 'frontmatter' && keys(english) !== keys(translation)) problems.push('frontmatter keys differ');
    if (file.endsWith('.mdx') && kind(english).startsWith('heading')) {
      const id = /\[#([^\]]+)\]\s*$/.exec(english)?.[1] ?? slug(english);
      if (!translation.trimEnd().endsWith(` [#${id}]`)) problems.push(`heading needs the english anchor [#${id}]`);
    }
  }
  for (const term of keep) {
    const re = new RegExp(`(?<![A-Za-z])${term}(?![A-Za-z])`, 'i');
    if (re.test(a.words) && !new RegExp(term, 'i').test(b.words)) problems.push(`lost the name ${term}`);
  }
  if ((b.words.match(/hack ?club/gi) ?? []).some((name) => name !== 'Hack Club')) problems.push('write "Hack Club" exactly');
  return problems;
}
