import { DocPage } from '@/components/doc-page';

export default async function Home() {
  return <DocPage slugs={[]} />;
}

export async function getConfig() {
  return { render: 'static' } as const;
}
