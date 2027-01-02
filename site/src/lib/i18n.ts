import { defineI18n } from 'fumadocs-core/i18n';
import { uiTranslations } from 'fumadocs-ui/i18n';
import config from '../../i18n/config.json';
import english from '../../i18n/ui.json';
import es from '../../i18n/ui/es.json';
import ja from '../../i18n/ui/ja.json';
import ptBR from '../../i18n/ui/pt-BR.json';
import zhCN from '../../i18n/ui/zh-CN.json';
import recordEs from '../../i18n/record/es.json';
import recordJa from '../../i18n/record/ja.json';
import recordPtBR from '../../i18n/record/pt-BR.json';
import recordZhCN from '../../i18n/record/zh-CN.json';

export const origin = 'https://dactyl.fly';
export const translations = config.languages;
export const i18n = defineI18n({ defaultLanguage: 'en', languages: ['en', ...translations], hideLocale: 'default-locale' });

const strings: Record<string, Record<string, string>> = { en: english, 'zh-CN': zhCN, ja, 'pt-BR': ptBR, es };
const names: Record<string, string> = { en: 'English', 'zh-CN': '简体中文', ja: '日本語', 'pt-BR': 'Português (Brasil)', es: 'Español' };
export const records: Record<string, Record<string, unknown>> = { 'zh-CN': recordZhCN, ja: recordJa, 'pt-BR': recordPtBR, es: recordEs };

export const t = (lang: string, key: keyof typeof english) => strings[lang]?.[key] ?? english[key];

export function langOf(path: string) {
  const first = path.split('/')[1] ?? '';
  return translations.includes(first) ? first : 'en';
}

export const sourceFile = (slugs: string[]) => `site/content/docs/${slugs.join('/') || 'index'}.mdx`;
export const isTranslated = (lang: string, slugs: string[]) => records[lang]?.[sourceFile(slugs)] !== undefined;
export const urlIn = (lang: string, path: string) => (lang === 'en' ? path : `/${lang}${path === '/' ? '' : path}`);

// a link to a page that has a translation stays in the reader's language
export function localize(lang: string, href: string) {
  if (lang === 'en' || !href.startsWith('/') || href.startsWith('//')) return href;
  const [, path = '/', rest = ''] = /^([^?#]*)(.*)$/.exec(href) ?? [];
  return isTranslated(lang, path.split('/').filter(Boolean)) ? urlIn(lang, path) + rest : href;
}

const ui = i18n.translations().extend(uiTranslations());
for (const lang of i18n.languages) {
  const own = Object.entries(strings[lang] ?? {}).flatMap(([key, value]) =>
    lang !== 'en' && key.startsWith('fd.') ? [[key.slice(3), value]] : [],
  );
  ui.add({ [lang]: { ...Object.fromEntries(own), displayName: names[lang] } });
}
export const uiStrings = ui;
