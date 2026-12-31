import { Mascot } from './mascot';

export function S({ v, href }: { v: string; href?: string }) {
  const Tag = href ? 'a' : 'span';
  return (
    <Tag className="dx-state" data-s={v} href={href}>
      {v}
    </Tag>
  );
}

export function Hero() {
  return (
    <div className="dx-hero not-prose">
      <Mascot size={120} />
      <div>
        <h1>Dactyl</h1>
        <p className="text-fd-muted-foreground text-lg">
          Open source, cross-compatible terminal multiplexer for coding agents following Herdr's base, Rex's standards, and your flow in mind.
        </p>
      </div>
    </div>
  );
}
