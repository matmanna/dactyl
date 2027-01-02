import type { ReactNode } from 'react';
import { SiteLayout } from '@/components/site-layout';

export default function Layout({ children }: { children: ReactNode }) {
  return <SiteLayout lang="en">{children}</SiteLayout>;
}

export async function getConfig() {
  return { render: 'static' } as const;
}
