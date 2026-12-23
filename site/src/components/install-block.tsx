'use client';

import { useEffect, useState } from 'react';
import { track } from '@/lib/analytics';

const SYSTEMS = {
  linux: { command: 'curl -fsSL https://get.dactyl.fly | sh', note: 'x86_64, aarch64' },
  windows: { command: 'powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"', note: 'x86_64' },
} as const;

type System = keyof typeof SYSTEMS;

export function InstallBlock() {
  const [system, setSystem] = useState<System>('linux');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (/windows/i.test(navigator.userAgent)) setSystem('windows');
  }, []);

  const { command, note } = SYSTEMS[system];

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
          {(Object.keys(SYSTEMS) as System[]).map((name) => (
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
    </figure>
  );
}
