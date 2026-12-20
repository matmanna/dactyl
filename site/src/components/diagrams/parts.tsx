import type { ReactNode } from 'react';

export type Kind = 'ours' | 'theirs' | 'later';

export function Figure({
  id,
  title,
  desc,
  width,
  height,
  text,
  children,
}: {
  id: string;
  title: string;
  desc: string;
  width: number;
  height: number;
  text: ReactNode;
  children: ReactNode;
}) {
  return (
    <figure className="dx-figure not-prose">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={`${id}-t ${id}-d`}>
        <title id={`${id}-t`}>{title}</title>
        <desc id={`${id}-d`}>{desc}</desc>
        <defs>
          <marker id={`${id}-a`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0L10 5L0 10z" className="dx-arrow" />
          </marker>
        </defs>
        {children}
      </svg>
      <details>
        <summary>text version</summary>
        {text}
      </details>
    </figure>
  );
}

export function Node({
  x,
  y,
  w,
  h,
  title,
  sub,
  kind = 'theirs',
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
  sub?: string[];
  kind?: Kind;
}) {
  const lines = sub ?? [];
  const top = y + h / 2 - (lines.length * 15) / 2 + 4;
  return (
    <g className={`dx-node${kind === 'ours' ? ' dx-ours' : ''}${kind === 'later' ? ' dx-later' : ''}`}>
      <rect x={x} y={y} width={w} height={h} rx={10} strokeWidth={kind === 'ours' ? 1.6 : 1} />
      <text x={x + w / 2} y={top - 4} textAnchor="middle" fontWeight={600}>
        {title}
      </text>
      {lines.map((l, i) => (
        <text key={l} className="dx-sub" x={x + w / 2} y={top + 13 + i * 15} textAnchor="middle">
          {l}
        </text>
      ))}
    </g>
  );
}

export function Edge({ d, fig, dash, both }: { d: string; fig: string; dash?: boolean; both?: boolean }) {
  return (
    <path
      d={d}
      className={`dx-edge${dash ? ' dx-dash' : ''}`}
      markerEnd={`url(#${fig}-a)`}
      markerStart={both ? `url(#${fig}-a)` : undefined}
    />
  );
}

export function Label({ x, y, children, anchor = 'middle', sub }: { x: number; y: number; children: ReactNode; anchor?: 'start' | 'middle' | 'end'; sub?: boolean }) {
  return (
    <text x={x} y={y} textAnchor={anchor} className={`dx-label${sub ? ' dx-sub' : ''}`}>
      {children}
    </text>
  );
}

export function Key() {
  return (
    <p className="dx-key">
      <span className="dx-k dx-k-ours" /> dactyl <span className="dx-k" /> herdr or other <span className="dx-k dx-k-later" /> planned, not built
    </p>
  );
}
