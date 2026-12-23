'use client';
import { useEffect, type ReactNode } from 'react';
import { RootProvider } from 'fumadocs-ui/provider/waku';
import { start } from '@/lib/analytics';
import StaticSearchDialog from './search';

export function Provider({ children }: { children: ReactNode }) {
  useEffect(start, []);
  return <RootProvider search={{ SearchDialog: StaticSearchDialog }}>{children}</RootProvider>;
}
