import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { ComponentProps } from 'react';
import { createRelativeLink } from 'fumadocs-ui/mdx';
import { DocsBody, DocsDescription, DocsPage, DocsTitle } from 'fumadocs-ui/layouts/docs/page';
import { unstable_notFound } from 'waku/router/server';
import { source } from '@/lib/source';
import { getMDXComponents } from '@/components/mdx';
import { outdated } from '@/lib/blocks.mjs';
import { isTranslated, localize, origin, records, sourceFile, t, translations, urlIn } from '@/lib/i18n';

// the build runs in site/, and a deploy sends nothing above it
const isOutdated = (lang: string, slugs: string[]) => {
  const file = sourceFile(slugs);
  return outdated(file, readFileSync(join(process.cwd(), file.replace(/^site\//, '')), 'utf8'), records[lang]?.[file]);
};

function Addresses({ lang, slugs, path }: { lang: string; slugs: string[]; path: string }) {
  const others = translations.filter((other) => isTranslated(other, slugs));
  const own = lang === 'en' || isTranslated(lang, slugs);
  return (
    <>
      <link rel="canonical" href={origin + urlIn(own ? lang : 'en', path)} />
      {own && others.length > 0
        ? [...['en', ...others].map((other) => [other, other]), ['x-default', 'en']].map(([code, other]) => (
            <link key={code} rel="alternate" hrefLang={code} href={origin + urlIn(other!, path)} />
          ))
        : null}
    </>
  );
}

export async function DocPage({ slugs, lang = 'en' }: { slugs: string[]; lang?: string }) {
  const page = source.getPage(slugs, lang);
  if (!page) unstable_notFound();

  const { body: MDX, toc } = await page.data.load();
  const title = slugs.length === 0 ? 'Dactyl' : `${page.data.title} | Dactyl`;
  const path = slugs.length ? `/${slugs.join('/')}` : '/';
  const translated = lang !== 'en' && isTranslated(lang, slugs);
  const text = lang !== 'en' && !translated ? 'en' : undefined;

  const Relative = createRelativeLink(source, page);
  const a = (props: ComponentProps<typeof Relative>) => <Relative {...props} href={props.href && localize(lang, props.href)} />;

  return (
    <DocsPage toc={toc}>
      <title>{title}</title>
      <Addresses lang={lang} slugs={slugs} path={path} />
      {text ? <p className="dx-notice">{t(lang, 'notice.untranslated')}</p> : null}
      {translated && isOutdated(lang, slugs) ? (
        <p className="dx-notice">
          {t(lang, 'notice.outdated')}{' '}
          <a href={path} hrefLang="en">
            {t(lang, 'notice.english')}
          </a>
        </p>
      ) : null}
      {page.data.title && slugs.length > 0 ? <DocsTitle lang={text}>{page.data.title}</DocsTitle> : null}
      {page.data.description ? <DocsDescription lang={text}>{page.data.description}</DocsDescription> : null}
      <DocsBody lang={text}>
        <MDX components={getMDXComponents({ a }, lang)} />
      </DocsBody>
    </DocsPage>
  );
}

export function docPaths() {
  return source
    .generateParams()
    .filter((item) => item.lang === 'en')
    .map((item) => item.slug)
    .filter((slug) => slug.length > 0);
}
