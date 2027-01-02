'use client';
import { useEffect, useId, useRef, useState } from 'react';

// redrawn from brand/app-icon.svg (64 unit viewBox): tile, head, far wing with three fingers, mouth, eye
const BODY =
  'M11 8C19 6 29 8 36 13C44 16 50 22 53 28C56.5 29 60 30.5 61 33.5C62 36.5 59.5 38.5 56.5 38.5C53 38.5 49.5 39 47.5 39.6C46 40.1 46 40.9 47.5 41.2C49.5 41.6 51.5 41.6 53.5 41.8C56 42.2 56.3 45.3 54 46C51 47 48.5 48 46.5 49.5C44 52 42 55 41 58L41.6 64L15 64A15 15 0 0 1 0 49L0 40.8C3 40.9 5 43.4 6.5 46C8 48.5 9.5 50 11 50.3C12.3 50.5 12.8 49.8 12.4 49C11.6 45.5 11 42 11 39C11 34 12.5 29.5 15 26.5C16 25.2 15.8 24.2 14.6 23.3C11.5 21 9 18 7 15C4.5 11.5 7 8.5 11 8Z';
const TILE = 'M15 0H49A15 15 0 0 1 64 15V49A15 15 0 0 1 49 64H15A15 15 0 0 1 0 49V15A15 15 0 0 1 15 0Z';
const WING = 'M38.5 58.5C43 57.5 46 55 47.9 51.9C48.4 51 49.9 51.3 49.9 52.4C49.2 57 46.5 61.3 42.6 64L38.5 64Z';
const EYE = { x: 33, y: 33 };
const REACH = 1.6;

function useReducedMotion() {
  const [reduced, setReduced] = useState(true);
  useEffect(() => {
    const q = window.matchMedia('(prefers-reduced-motion: reduce)');
    setReduced(q.matches);
    const on = () => setReduced(q.matches);
    q.addEventListener('change', on);
    return () => q.removeEventListener('change', on);
  }, []);
  return reduced;
}

export function Mascot({ size = 160, label = 'Dactyl, a small pterodactyl' }: { size?: number; label?: string }) {
  const id = useId().replace(/:/g, '');
  const svg = useRef<SVGSVGElement>(null);
  const reduced = useReducedMotion();
  const [look, setLook] = useState({ x: 0, y: 0 });
  const [blink, setBlink] = useState(false);
  const [hop, setHop] = useState(0);
  const [waved, setWaved] = useState(false);

  // eye follows the pointer, a little
  useEffect(() => {
    if (reduced) {
      setLook({ x: 0, y: 0 });
      return;
    }
    let frame = 0;
    const move = (e: PointerEvent) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const el = svg.current;
        if (!el) return;
        const r = el.getBoundingClientRect();
        const ex = r.left + (EYE.x / 64) * r.width;
        const ey = r.top + (EYE.y / 64) * r.height;
        const dx = e.clientX - ex;
        const dy = e.clientY - ey;
        const d = Math.hypot(dx, dy) || 1;
        const k = Math.min(1, d / 240) * REACH;
        setLook({ x: (dx / d) * k, y: (dy / d) * k });
      });
    };
    window.addEventListener('pointermove', move, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('pointermove', move);
    };
  }, [reduced]);

  // blink at irregular intervals
  useEffect(() => {
    if (reduced) return;
    let t = 0;
    const next = () => {
      t = window.setTimeout(() => {
        setBlink(true);
        window.setTimeout(() => setBlink(false), 140);
        next();
      }, 2200 + Math.random() * 5200);
    };
    next();
    return () => window.clearTimeout(t);
  }, [reduced]);

  // hop when the reader copies something: a code block copy button flips to data-checked, or a native copy
  useEffect(() => {
    if (reduced) return;
    const jump = () => setHop((n) => n + 1);
    const seen = new MutationObserver((list) => {
      for (const m of list) {
        const el = m.target as HTMLElement;
        if (m.attributeName === 'data-checked' && el.hasAttribute('data-checked')) jump();
      }
    });
    seen.observe(document.body, { attributes: true, attributeFilter: ['data-checked'], subtree: true });
    document.addEventListener('copy', jump);
    return () => {
      seen.disconnect();
      document.removeEventListener('copy', jump);
    };
  }, [reduced]);

  useEffect(() => {
    if (reduced) return;
    const t = window.setTimeout(() => setWaved(true), 1400);
    return () => window.clearTimeout(t);
  }, [reduced]);

  const motion = !reduced;
  return (
    <svg
      ref={svg}
      key={hop}
      className={`dx-mascot${motion && hop > 0 ? ' dx-hop' : ''}`}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role="img"
      aria-label={label}
    >
      <defs>
        <linearGradient id={`${id}b`} x1="60" y1="2" x2="4" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#2E5BFF" />
          <stop offset=".3" stopColor="#6C93FF" />
          <stop offset=".58" stopColor="#B7A8FF" />
          <stop offset=".82" stopColor="#FFB3A1" />
          <stop offset="1" stopColor="#FFD98A" />
        </linearGradient>
        <radialGradient id={`${id}g`} cx="10" cy="58" r="30" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFD98A" stopOpacity=".9" />
          <stop offset="1" stopColor="#FFD98A" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${id}w`} x1="54" y1="10" x2="10" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" />
          <stop offset=".4" stopColor="#fff" stopOpacity=".98" />
          <stop offset=".75" stopColor="#fff" stopOpacity=".8" />
          <stop offset="1" stopColor="#fff" stopOpacity=".55" />
        </linearGradient>
        <linearGradient id={`${id}e`} x1="34" y1="29" x2="32" y2="37.5" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1A2478" />
          <stop offset="1" stopColor="#4A5BD6" />
        </linearGradient>
        <linearGradient id={`${id}m`} x1="46" y1="41" x2="56.5" y2="40.5" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1A2478" stopOpacity=".9" />
          <stop offset="1" stopColor="#4A5BD6" stopOpacity=".2" />
        </linearGradient>
        <filter id={`${id}s`} x="-20" y="-20" width="104" height="104" filterUnits="userSpaceOnUse">
          <feGaussianBlur stdDeviation="2.4" />
        </filter>
        <clipPath id={`${id}c`}>
          <path d={TILE} />
        </clipPath>
      </defs>
      <path d={TILE} fill={`url(#${id}b)`} />
      <path d={TILE} fill={`url(#${id}g)`} />
      <g className={`dx-wing${motion && !waved ? ' dx-wave' : ''}`}>
        <path d={WING} fill="#fff" fillOpacity=".7" />
        <ellipse cx="48.9" cy="50.5" rx=".75" ry="1.35" transform="rotate(5 48.9 50.5)" fill="#fff" fillOpacity=".8" />
        <ellipse cx="49.8" cy="50.85" rx=".75" ry="1.35" transform="rotate(40 49.8 50.85)" fill="#fff" fillOpacity=".8" />
        <ellipse cx="50.25" cy="51.6" rx=".75" ry="1.35" transform="rotate(75 50.25 51.6)" fill="#fff" fillOpacity=".8" />
      </g>
      <g clipPath={`url(#${id}c)`}>
        <path d={BODY} transform="translate(-1 3)" filter={`url(#${id}s)`} fill="#1B2A8C" fillOpacity=".38" />
      </g>
      <path d="M45.5 40.5L57.6 37.6Q54.4 40.2 55.8 43.2L46 43Z" fill={`url(#${id}m)`} />
      <path d={BODY} fill={`url(#${id}w)`} />
      <g style={{ transform: `translate(${look.x}px, ${look.y}px)` }} className="dx-eye">
        <ellipse
          cx={EYE.x}
          cy={EYE.y}
          rx="3.4"
          ry="4.2"
          fill={`url(#${id}e)`}
          className={blink ? 'dx-blink' : undefined}
        />
      </g>
    </svg>
  );
}

// the head alone, for an edge it can look out from
export function Peek() {
  const id = useId();
  return (
    <svg className="dx-peek" viewBox="22 10 42 50" width="84" height="100" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}w`} x1="54" y1="10" x2="18" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" />
          <stop offset=".5" stopColor="#FBFAFF" />
          <stop offset=".8" stopColor="#E6DEFF" />
          <stop offset="1" stopColor="#FFD9CC" />
        </linearGradient>
        <linearGradient id={`${id}e`} x1="34" y1="29" x2="32" y2="37.5" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1A2478" />
          <stop offset="1" stopColor="#4A5BD6" />
        </linearGradient>
      </defs>
      <g transform="rotate(-8 22 60)">
        <path d="M45 38L57 38.2Q54.6 40.4 55.8 43.2L45 43Z" fill="#4A5BD6" />
        <path d={BODY} fill={`url(#${id}w)`} />
        <ellipse cx={EYE.x} cy={EYE.y} rx="3.4" ry="4.2" fill={`url(#${id}e)`} />
      </g>
    </svg>
  );
}
