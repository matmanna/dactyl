import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const root = process.env.I18N_ROOT ?? fileURLToPath(new URL('../../../', import.meta.url));
export const at = (path) => join(root, path);
export const read = (path) => (existsSync(at(path)) ? readFileSync(at(path), 'utf8') : undefined);
export const json = (path, otherwise) => {
  const text = read(path);
  return text === undefined ? otherwise : JSON.parse(text);
};
export const config = () => json('site/i18n/config.json');
export const keep = () => json('site/i18n/glossary.json', { keep: [] }).keep;
export const recordPath = (lang) => `site/i18n/record/${lang}.json`;
export const target = (file, lang) => file.translation.replace('{lang}', lang);
