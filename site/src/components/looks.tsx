'use client';

import { useEffect, useState } from 'react';

const LOOKS = [
  { id: 'dark', label: 'Dark', chrome: '#1E1F23', ground: '#17181B', ink: '#ECEDEF', accent: '#2F6FD6', glass: true },
  { id: 'night', label: 'Night', chrome: '#151B26', ground: '#0F141C', ink: '#E6EAF2', accent: '#58BBD8' },
  { id: 'mocha', label: 'Mocha', chrome: '#1E1E2E', ground: '#181825', ink: '#CDD6F4', accent: '#B4BEFE' },
  { id: 'light', label: 'Light', chrome: '#F3F3F5', ground: '#FFFFFF', ink: '#1B1C20', accent: '#2563D9', glass: true },
];

const SHOTS = LOOKS.flatMap(({ id, label, glass }) => [
  { id, label },
  ...(glass ? [{ id: `${id}-glass`, label: `${label} glass` }] : []),
]);

export function Looks() {
  const [look, setLook] = useState('dark');
  const [glass, setGlass] = useState(false);
  const shown = glass ? `${look}-glass` : look;

  const pick = (id: string) => {
    setLook(id);
    if (!LOOKS.find((l) => l.id === id)?.glass) setGlass(false);
  };

  // only dark and light have a glass version, in the app too
  const toggleGlass = (on: boolean) => {
    if (on && !LOOKS.find((l) => l.id === look)?.glass) setLook('dark');
    setGlass(on);
  };

  useEffect(() => {
    if (!document.documentElement.classList.contains('dark')) setLook('light');
  }, []);

  return (
    <figure className="dx-looks not-prose">
      <div className="dx-looks-window">
        {SHOTS.map(({ id, label }) => (
          <img
            key={id}
            src={`/showcase/look-${id}.webp`}
            width={1280}
            height={600}
            data-on={id === shown}
            aria-hidden={id !== shown}
            alt={`Dactyl in the ${label} look: four sessions in the sidebar, tests and a git log side by side`}
          />
        ))}
      </div>
      <fieldset>
        <legend className="sr-only">look</legend>
        {LOOKS.map(({ id, label, chrome, ground, ink, accent }) => (
          <label key={id}>
            <input type="radio" name="look" value={id} checked={id === look} onChange={() => pick(id)} />
            <svg viewBox="0 0 44 28" width="44" height="28" aria-hidden="true">
              <rect width="44" height="28" rx="6" fill={chrome} />
              <rect x="13" y="4" width="27" height="20" rx="3" fill={ground} />
              <path d="M4 8h5M4 13h4" stroke={ink} strokeWidth="2" strokeLinecap="round" />
              <path d="M17 9h9" stroke={accent} strokeWidth="2" strokeLinecap="round" />
            </svg>
            {label}
          </label>
        ))}
        <label className="dx-looks-glass">
          <input type="checkbox" role="switch" checked={glass} onChange={(e) => toggleGlass(e.target.checked)} />
          <span className="dx-switch" aria-hidden="true" />
          Glass
        </label>
      </fieldset>
    </figure>
  );
}
