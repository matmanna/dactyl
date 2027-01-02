import type { PageProps } from 'waku/router';
import { DocPage, docPaths } from '@/components/doc-page';
import { translations } from '@/lib/i18n';

export default async function Page({ lang, slugs }: PageProps<'/[lang]/[...slugs]'>) {
  return <DocPage slugs={slugs} lang={lang} />;
}

export async function getConfig() {
  return {
    render: 'static' as const,
    staticPaths: translations.flatMap((lang) => docPaths().map((slugs) => [lang, ...slugs])),
  } as const;
}
