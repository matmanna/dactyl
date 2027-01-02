'use client';
import { useEffect, type ReactNode } from 'react';
import { RootProvider } from 'fumadocs-ui/provider/waku';
import { i18nProvider } from 'fumadocs-ui/i18n';
import { uiStrings } from '@/lib/i18n';
import { useLang } from '@/lib/use-lang';
import { start } from '@/lib/analytics';
import StaticSearchDialog from './search';
import { CopyCard } from './star-prompts';

export function Provider({ children }: { children: ReactNode }) {
  useEffect(start, []);
  const lang = useLang();
  return (
    <RootProvider i18n={i18nProvider(uiStrings, lang)} search={{ SearchDialog: StaticSearchDialog }}>
      {children}
      <CopyCard />
    </RootProvider>
  );
}
