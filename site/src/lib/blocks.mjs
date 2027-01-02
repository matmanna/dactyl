import { createHash } from 'node:crypto';

/** @typedef {{ key: string, text: string, sep: string }} Block */

/** @param {string} text */
export const hash = (text) => createHash('sha256').update(text).digest('hex').slice(0, 16);

/**
 * blank lines part the blocks; a code fence stays whole, and a heading or a table row of html starts its own
 * @param {string} source
 * @returns {{ lead: string, blocks: Block[] }}
 */
export function splitMarkdown(source) {
  const lines = source.split(/(?<=\n)/);
  /** @type {Block[]} */
  const blocks = [];
  let lead = '';
  let open = false;
  let fence = '';
  let i = 0;
  const push = (/** @type {string} */ line) => {
    const last = /** @type {Block} */ (blocks.at(-1));
    last.text += last.sep + line.replace(/\n$/, '');
    last.sep = line.endsWith('\n') ? '\n' : '';
  };
  const start = () => {
    blocks.push({ key: String(blocks.length), text: '', sep: '' });
    open = true;
  };
  if (lines[0] === '---\n') {
    start();
    push(/** @type {string} */ (lines[i++]));
    while (i < lines.length) {
      const line = /** @type {string} */ (lines[i++]);
      push(line);
      if (line === '---\n') break;
    }
    open = false;
  }
  for (; i < lines.length; i++) {
    const line = /** @type {string} */ (lines[i]);
    if (fence) {
      push(line);
      if (line.trim().startsWith(fence)) fence = '';
      continue;
    }
    if (!line.trim()) {
      const last = blocks.at(-1);
      if (last) last.sep += line;
      else lead += line;
      open = false;
      continue;
    }
    const heading = /^#{1,6} /.test(line);
    if (!open || heading || line.startsWith('<tr')) start();
    push(line);
    if (heading) open = false;
    fence = /^\s*(```|~~~)/.exec(line)?.[1] ?? '';
  }
  return { lead, blocks };
}

/** @param {string} source */
export function splitJson(source) {
  const blocks = Object.entries(JSON.parse(source)).map(([key, text]) => {
    if (typeof text !== 'string') throw new Error(`${key} is not a string`);
    return { key, text, sep: '' };
  });
  return { lead: '', blocks };
}

/** @param {string} file @param {string} source */
export const split = (file, source) => (file.endsWith('.json') ? splitJson(source) : splitMarkdown(source));

/** @param {string} file @param {string} source @returns {string[] | Record<string, string>} */
export function recordOf(file, source) {
  const { blocks } = split(file, source);
  return file.endsWith('.json') ? Object.fromEntries(blocks.map((b) => [b.key, hash(b.text)])) : blocks.map((b) => hash(b.text));
}

/** @param {string} file @param {string} english @param {unknown} record */
export const outdated = (file, english, record) => JSON.stringify(recordOf(file, english)) !== JSON.stringify(record);

/**
 * which translated block each english block can keep. `from` is its position in the translation
 * @param {string[]} old recorded hashes
 * @param {string[]} now english hashes
 * @returns {{ steps: { state: 'same' | 'changed' | 'new', from?: number }[], removed: number[] }}
 */
export function diff(old, now) {
  /** @type {any} */
  const length = Array.from({ length: old.length + 1 }, () => new Array(now.length + 1).fill(0));
  for (let i = old.length - 1; i >= 0; i--)
    for (let j = now.length - 1; j >= 0; j--)
      length[i][j] = old[i] === now[j] ? length[i + 1][j + 1] + 1 : Math.max(length[i + 1][j], length[i][j + 1]);

  /** @type {{ state: 'same' | 'changed' | 'new', from?: number }[]} */
  const steps = now.map(() => ({ state: 'new' }));
  /** @type {number[]} */
  let olds = [];
  /** @type {number[]} */
  let news = [];
  const pair = () => {
    news.forEach((j, n) => {
      if (n < olds.length) steps[j] = { state: 'changed', from: olds[n] };
    });
    olds = [];
    news = [];
  };
  let i = 0;
  let j = 0;
  while (i < old.length || j < now.length) {
    if (i < old.length && j < now.length && old[i] === now[j]) {
      pair();
      steps[j++] = { state: 'same', from: i++ };
    } else if (j >= now.length || (i < old.length && length[i + 1][j] >= length[i][j + 1])) olds.push(i++);
    else news.push(j++);
  }
  pair();

  // a block that only moved keeps its translation
  const taken = new Set(steps.filter((s) => s.state === 'same').map((s) => s.from));
  steps.forEach((step, at) => {
    if (step.state === 'same') return;
    const from = old.findIndex((h, n) => h === now[at] && !taken.has(n));
    if (from < 0) return;
    taken.add(from);
    steps[at] = { state: 'same', from };
  });
  const used = new Set(steps.map((s) => s.from));
  return { steps, removed: [...old.keys()].filter((n) => !used.has(n)) };
}
