import { createRelativeLink } from 'fumadocs-ui/mdx';
import { DocsBody, DocsDescription, DocsPage, DocsTitle } from 'fumadocs-ui/layouts/docs/page';
import { unstable_notFound } from 'waku/router/server';
import { source } from '@/lib/source';
import { getMDXComponents } from '@/components/mdx';
import { PageEnd } from '@/components/star-prompts';

export async function DocPage({ slugs }: { slugs: string[] }) {
  const page = source.getPage(slugs);
  if (!page) unstable_notFound();

  const { body: MDX, toc } = await page.data.load();
  const title = slugs.length === 0 ? 'Dactyl' : `${page.data.title} | Dactyl`;
  return (
    <DocsPage toc={toc} slots={{ footer: PageEnd }}>
      <title>{title}</title>
      {page.data.title && slugs.length > 0 ? <DocsTitle>{page.data.title}</DocsTitle> : null}
      {page.data.description ? <DocsDescription>{page.data.description}</DocsDescription> : null}
      <DocsBody>
        <MDX components={getMDXComponents({ a: createRelativeLink(source, page) })} />
      </DocsBody>
    </DocsPage>
  );
}

export function docPaths() {
  return source
    .generateParams()
    .map((item) => item.slug)
    .filter((slug) => slug.length > 0);
}
