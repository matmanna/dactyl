import type { PageProps } from 'waku/router';
import { DocPage } from '@/components/doc-page';
import { translations } from '@/lib/i18n';

export default async function Home({ lang }: PageProps<'/[lang]'>) {
  return <DocPage slugs={[]} lang={lang} />;
}

export async function getConfig() {
  return { render: 'static' as const, staticPaths: translations } as const;
}
