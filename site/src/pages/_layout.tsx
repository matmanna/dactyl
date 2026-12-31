import type { ReactNode } from 'react';
import { DocsLayout } from 'fumadocs-ui/layouts/docs';
import { StarNote } from '@/components/star-prompts';
import { source } from '@/lib/source';
import { baseOptions } from '@/lib/layout.shared';

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <DocsLayout {...baseOptions()} tree={source.getPageTree()} sidebar={{ footer: <StarNote /> }}>
      {children}
    </DocsLayout>
  );
}

export async function getConfig() {
  return { render: 'static' } as const;
}
