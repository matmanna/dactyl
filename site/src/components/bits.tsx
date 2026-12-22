import type { ReactNode } from 'react';
import { Callout } from 'fumadocs-ui/components/callout';
import { Mascot } from './mascot';

export function S({ v, href }: { v: string; href?: string }) {
  if (href) {
    return (
      <a className="dx-state" data-s={v} href={href}>
        {v}
      </a>
    );
  }
  return (
    <span className="dx-state" data-s={v}>
      {v}
    </span>
  );
}

export function Unverified({ children }: { children?: ReactNode }) {
  return (
    <Callout type="warn" title="not verified while writing these docs">
      {children ?? 'the commands below were not run when this page was written. they come from the repo scripts and plan notes named on this page.'}
    </Callout>
  );
}

export function Hero() {
  return (
    <div className="dx-hero not-prose">
      <Mascot size={148} />
      <div>
        <h1>Dactyl</h1>
        <p className="text-fd-muted-foreground text-lg">
          Open source terminal multiplexer for coding agents following Herdr's base, Rex's standards, and your flow in mind.
        </p>
      </div>
    </div>
  );
}
