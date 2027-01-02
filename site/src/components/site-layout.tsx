import type { ReactNode } from 'react';
import { DocsLayout } from 'fumadocs-ui/layouts/docs';
import { LanguageMenu } from '@/components/language-menu';
import { StarBubble, StarNote } from '@/components/star-prompts';
import { t } from '@/lib/i18n';
import { source } from '@/lib/source';
import { baseOptions } from '@/lib/layout.shared';

function tree(lang: string) {
  const found = source.getPageTree(lang);
  if (lang === 'en') return found;
  return {
    ...found,
    children: found.children.map((node) =>
      node.type === 'separator' && typeof node.name === 'string'
        ? { ...node, name: t(lang, `sidebar.${node.name}` as Parameters<typeof t>[1]) ?? node.name }
        : node,
    ),
  };
}

export function SiteLayout({ lang, children }: { lang: string; children: ReactNode }) {
  return (
    <DocsLayout
      {...baseOptions(lang)}
      tree={tree(lang)}
      slots={{ languageSelect: false }}
      sidebar={{
        // the note comes first: its styles find the social bar right before it
        footer: (
          <>
            <StarNote />
            <LanguageMenu at="full" />
          </>
        ),
        banner: <LanguageMenu at="drawer" />,
      }}
    >
      {children}
      <StarBubble />
    </DocsLayout>
  );
}
