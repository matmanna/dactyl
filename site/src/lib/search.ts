import { createFromSource } from 'fumadocs-core/search/server';
import { source } from './source';

// one index for each language, so nobody downloads the others
export const searchIn = (lang: string) =>
  createFromSource(Object.assign(Object.create(source), { _i18n: undefined, getPages: () => source.getPages(lang) }) as typeof source).staticGET;
