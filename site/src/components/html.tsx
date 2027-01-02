'use client';
import type { ReactNode } from 'react';
import { t } from '@/lib/i18n';
import { useLang } from '@/lib/use-lang';

export function Html({ children }: { children: ReactNode }) {
  const lang = useLang();
  return (
    <html lang={lang} suppressHydrationWarning>
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="icon" href="/icon.svg" type="image/svg+xml" />
        <meta name="description" content={t(lang, 'meta.description')} />
      </head>
      <body className="flex flex-col min-h-screen">{children}</body>
    </html>
  );
}
