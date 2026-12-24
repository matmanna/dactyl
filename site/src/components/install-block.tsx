'use client';

import { useEffect, useState } from 'react';
import { track } from '@/lib/analytics';

// add a target here when https://get.dactyl.fly/releases/core/latest.json lists it
const PUBLISHED: string[] = ['linux-x86_64', 'linux-aarch64'];

const BUILDS = [
  { system: 'linux', arch: 'x86_64', label: 'linux x86_64' },
  { system: 'linux', arch: 'aarch64', label: 'linux arm (aarch64)' },
  { system: 'windows', arch: 'x86_64', label: 'windows' },
  { system: 'macos', arch: 'aarch64', label: 'macos' },
];

const COMMANDS = {
  linux: 'curl -fsSL https://get.dactyl.fly | sh',
  windows: 'powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"',
} as const;

type System = keyof typeof COMMANDS;

const published = (build: (typeof BUILDS)[number]) => PUBLISHED.includes(`${build.system}-${build.arch}`);
const archs = (system: System) => BUILDS.filter((b) => b.system === system && published(b)).map((b) => b.arch);
const SYSTEMS = (Object.keys(COMMANDS) as System[]).filter((system) => archs(system).length > 0);
const MISSING = BUILDS.filter((b) => !published(b)).map((b) => b.label);

export function InstallBlock() {
  const [system, setSystem] = useState<System>(SYSTEMS[0] ?? 'linux');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (/windows/i.test(navigator.userAgent) && SYSTEMS.includes('windows')) setSystem('windows');
  }, []);

  const command = COMMANDS[system];
  const note = archs(system).join(', ');

  async function copy() {
    await navigator.clipboard.writeText(command);
    document.dispatchEvent(new Event('copy'));
    track('install command copied', { system });
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <figure className="dx-install not-prose">
      <div className="dx-install-bar">
        <span className="dx-install-title">install the beta:</span>
        <div className="dx-install-tabs" role="tablist" aria-label="system">
          {SYSTEMS.map((name) => (
            <button key={name} type="button" role="tab" aria-selected={name === system} onClick={() => setSystem(name)}>
              {name}
            </button>
          ))}
        </div>
        <span className="dx-install-note">{note}</span>
        <button type="button" className="dx-install-copy" onClick={copy} aria-label={copied ? 'copied' : 'copy the command'}>
          {copied ? (
            <svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 8.5l3.2 3.2L13 4.5" />
            </svg>
          ) : (
            <svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <rect x="5.5" y="5.5" width="8" height="8" rx="1.8" />
              <path d="M10.5 5.5V4.3a1.8 1.8 0 0 0-1.8-1.8H4.3a1.8 1.8 0 0 0-1.8 1.8v4.4a1.8 1.8 0 0 0 1.8 1.8h1.2" />
            </svg>
          )}
        </button>
      </div>
      <pre className="dx-install-code">
        <code>{command}</code>
      </pre>
      {MISSING.length > 0 && <figcaption className="dx-install-missing">no build yet for {MISSING.join(', ')}</figcaption>}
    </figure>
  );
}
