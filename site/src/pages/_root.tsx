import type { ReactNode } from 'react';
import { Html } from '@/components/html';
import { Provider } from '@/components/provider';
import '@/styles/globals.css';

export default async function RootElement({ children }: { children: ReactNode }) {
  return (
    <Html>
      <Provider>{children}</Provider>
    </Html>
  );
}

export async function getConfig() {
  return { render: 'static' } as const;
}
