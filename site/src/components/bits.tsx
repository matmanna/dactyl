import { repo } from '@/lib/shared';
import { Mascot } from './mascot';

export function S({ v, href }: { v: string; href?: string }) {
  const Tag = href ? 'a' : 'span';
  return (
    <Tag className="dx-state" data-s={v} href={href}>
      {v}
    </Tag>
  );
}

export function Hero({ tagline }: { tagline: string }) {
  return (
    <div className="dx-hero not-prose">
      <Mascot size={120} />
      <div>
        <h1>Dactyl</h1>
        <p className="text-fd-muted-foreground text-lg">
          {tagline}
        </p>
      </div>
    </div>
  );
}

export function Released({ version, date }: { version: string; date: string }) {
  const day = new Date(date).toLocaleDateString('en-US', { dateStyle: 'long', timeZone: 'UTC' });
  return (
    <p className="dx-released">
      <time dateTime={date}>{day}</time>
      <a href={`${repo}/releases/tag/v${version}`} aria-label={`${version} on GitHub`} target="_blank" rel="noreferrer noopener">
        on GitHub
      </a>
    </p>
  );
}
