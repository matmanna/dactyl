import type { ReactNode } from 'react';
import { SiteLayout } from '@/components/site-layout';
import { translations } from '@/lib/i18n';

export default function Layout({ lang, children }: { lang: string; children: ReactNode }) {
  return <SiteLayout lang={lang}>{children}</SiteLayout>;
}

export async function getConfig() {
  return { render: 'static', staticPaths: translations } as const;
}
