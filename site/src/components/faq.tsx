'use client';
import { useEffect, type ComponentProps } from 'react';
import { Accordions } from 'fumadocs-ui/components/accordion';
import { useRouter } from 'waku/router/client';

export function Faq(props: ComponentProps<typeof Accordions>) {
  const { hash } = useRouter();
  // accordions open on hashchange, which the router's own navigation (links, search) never fires
  useEffect(() => {
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  }, [hash]);
  return <Accordions {...props} className="dx-faq" />;
}
