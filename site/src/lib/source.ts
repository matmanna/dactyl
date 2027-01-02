import { loader } from 'fumadocs-core/source';
import { docsRoute } from './shared';
import { i18n } from './i18n';
import { remarkFaqSearch } from './faq-search';
import { applyMdxPreset } from 'fumadocs-mdx/config';
import { defineDocs } from 'fumadocs-mdx/macro';
import { metaSchema, pageSchema } from 'fumadocs-core/source/schema';

const docs = defineDocs({
  dir: 'content/docs',
  docs: { schema: pageSchema, mdxOptions: applyMdxPreset({ remarkPlugins: [remarkFaqSearch] }) },
  meta: { schema: metaSchema },
});

export const source = loader(docs.toFumadocsSource(), {
  baseUrl: docsRoute,
  i18n,
});
