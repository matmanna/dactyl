import type { PageProps } from 'waku/router';
import { DocPage, docPaths } from '@/components/doc-page';

export default async function Page({ slugs }: PageProps<'/[...slugs]'>) {
  return <DocPage slugs={slugs} />;
}

export async function getConfig() {
  return {
    render: 'static' as const,
    staticPaths: docPaths(),
  } as const;
}
