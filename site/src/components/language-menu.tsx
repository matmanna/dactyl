'use client';

import { useSidebar } from 'fumadocs-ui/components/sidebar/base';
import { LanguageSelect, LanguageSelectText } from 'fumadocs-ui/layouts/shared/slots/language-select';

// lucide icons, like the rest of the sidebar
function Icon({ className, d }: { className: string; d: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

// the social links are at the foot of the sidebar, and at the head of the drawer on a phone
export function LanguageMenu({ at }: { at: 'full' | 'drawer' }) {
  const { mode } = useSidebar();

  if (mode !== at) return null;
  return (
    <LanguageSelect className={`dx-lang${at === 'full' ? ' mt-2' : ''}`}>
      <Icon className="size-4.5" d="m5 8 6 6M4 14l6-6 2-3M2 5h12M7 2h1M22 22l-5-10-5 10M14 18h6" />
      <LanguageSelectText />
      <Icon className="ms-auto size-3.5" d="m6 9 6 6 6-6" />
    </LanguageSelect>
  );
}
