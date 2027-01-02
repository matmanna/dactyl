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

const CHEST = 'M0 56L41 55.5C42.4 59 43 64 43 70L0 70Z';
const HEART = 'M48 75C42.5 71 37.5 66.8 37.5 61.8C37.5 58.2 40.2 55.8 43.2 55.8C45.3 55.8 47.1 57 48 58.9C48.9 57 50.7 55.8 52.8 55.8C55.8 55.8 58.5 58.2 58.5 61.8C58.5 66.8 53.5 71 48 75Z';
const ARM = 'M26 52C32 52.5 37.6 57.5 39.6 62.4C41 65.2 42.6 66.6 45 67.2C46.7 67.4 47.1 68.6 46.4 69.5C47.3 70.2 47 71.5 45.8 71.9C46 73 45 73.8 43.8 73.6C36.5 72.8 29.5 68.5 24 60Z';

const SMILE = 'M48.5 39.3C47.2 39.8 45.9 39.7 44.9 38.8C45.3 40.3 46.6 41.4 48.5 41.3Z';
const FAR_ARM = 'M62 61C60 59 57.5 60.2 56.6 62.2C55.4 65 53.6 66.6 51 67.2C49.3 67.4 48.9 68.6 49.6 69.5C48.7 70.2 49 71.5 50.2 71.9C50 73 51 73.8 52.2 73.6C57.5 72.8 61.5 69.5 63 65C63.4 63.4 63.1 62 62 61Z';

const HELD = 'translate(0 -2.4)';
const NEAR = 'translate(-2.8 -.4)';
const FAR = 'translate(3.2 -.4)';
// from the arms' coordinates back to the head and chest's, so an arm's underside takes the body's colour
const CHEST_SPACE = 'translate(48 65.4) scale(1.2821) translate(-31.5 -54.9)';

// looks out from an edge with a heart in its arms
export function Peek() {
  const id = useId();
  return (
    <svg className="dx-peek" viewBox="14 12 50 52" width="76" height="79" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}w`} x1="54" y1="10" x2="14" y2="72" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" />
          <stop offset=".5" stopColor="#FBFAFF" />
          <stop offset=".8" stopColor="#E6DEFF" />
          <stop offset="1" stopColor="#FFD9CC" />
        </linearGradient>
        <linearGradient id={`${id}e`} x1="34" y1="29" x2="32" y2="37.5" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1A2478" />
          <stop offset="1" stopColor="#4A5BD6" />
        </linearGradient>
        <linearGradient id={`${id}h`} x1="54" y1="55" x2="42" y2="75" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FF8095" />
          <stop offset="1" stopColor="#EE3F62" />
        </linearGradient>
        <linearGradient id={`${id}p`} href={`#${id}w`} gradientTransform={`translate(2.8 .4) ${CHEST_SPACE}`} />
        <linearGradient id={`${id}q`} href={`#${id}w`} gradientTransform={`translate(-3.2 .4) ${CHEST_SPACE}`} />
        <linearGradient id={`${id}n`} x1="36" y1="66" x2="33" y2="71" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={`${id}o`} x1="60" y1="66" x2="63" y2="71" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <clipPath id={`${id}k`} transform={HELD}>
          <path className="dx-peek-heart" d={HEART} />
        </clipPath>
        <filter id={`${id}s`} x="10" y="40" width="70" height="50" filterUnits="userSpaceOnUse">
          <feGaussianBlur stdDeviation=".95" />
        </filter>
        <linearGradient id={`${id}f`} x1="24" y1="56" x2="32" y2="60" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#000" />
          <stop offset="1" stopColor="#fff" />
        </linearGradient>
        <mask id={`${id}j`} maskUnits="userSpaceOnUse" x="10" y="40" width="50" height="50">
          <rect x="10" y="40" width="50" height="50" fill={`url(#${id}f)`} />
        </mask>
      </defs>
      <g fill={`url(#${id}w)`}>
        <path d={CHEST} />
        <g transform="rotate(-8 22 60)">
          <path d="M45 38L57 38.2Q54.6 40.4 55.8 43.2L45 43Z" fill="#4A5BD6" />
          <path d={BODY} />
          <path d={SMILE} fill="#4A5BD6" />
          <ellipse cx={EYE.x} cy={EYE.y} rx="3.4" ry="4.2" fill={`url(#${id}e)`} />
        </g>
        <g transform="translate(31.5 54.9) scale(.78) translate(-48 -65.4)">
          <g transform={HELD}>
            <path className="dx-peek-heart" d={HEART} fill={`url(#${id}h)`} />
          </g>
          {/* the arms' shadows fall on the heart only, elsewhere they draw a rim along the underside */}
          <g clipPath={`url(#${id}k)`}>
            <g transform={FAR}>
              <g className="dx-peek-far">
                <path d={FAR_ARM} transform="translate(.1 .5)" filter={`url(#${id}s)`} fill="#1B2A8C" fillOpacity=".42" />
              </g>
            </g>
          </g>
          <g transform={FAR}>
            <g className="dx-peek-far">
              <path d={FAR_ARM} fill={`url(#${id}q)`} />
              <path d={FAR_ARM} fill={`url(#${id}o)`} />
            </g>
          </g>
          <g clipPath={`url(#${id}k)`}>
            <g mask={`url(#${id}j)`} transform={NEAR}>
              <g className="dx-peek-arm">
                <path d={ARM} transform="translate(.1 .5)" filter={`url(#${id}s)`} fill="#1B2A8C" fillOpacity=".42" />
              </g>
            </g>
          </g>
          <g mask={`url(#${id}j)`} transform={NEAR}>
            <g className="dx-peek-arm">
              <path d={ARM} fill={`url(#${id}p)`} />
              <path d={ARM} fill={`url(#${id}n)`} />
            </g>
          </g>
        </g>
      </g>
    </svg>
  );
}
