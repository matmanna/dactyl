'use client';

import { useEffect, useState } from 'react';
import { track } from '@/lib/analytics';
import { t } from '@/lib/i18n';
import { useLang } from '@/lib/use-lang';

// add a target here when https://get.dactyl.fly/releases/core/latest.json lists it
const PUBLISHED: string[] = ['linux-x86_64', 'linux-aarch64', 'macos-aarch64', 'windows-x86_64'];

const BUILDS = [
  { system: 'linux', arch: 'x86_64', label: 'linux x86_64' },
  { system: 'linux', arch: 'aarch64', label: 'linux arm (aarch64)' },
  { system: 'windows', arch: 'x86_64', label: 'windows' },
  { system: 'macos', arch: 'aarch64', label: 'macos' },
];

const LINUX = PUBLISHED.filter((name) => name.startsWith('linux-')).map((name) => name.slice(6)).join(', ');

const WAYS = [
  { id: 'linux', label: 'linux', note: LINUX, command: 'curl -fsSL https://get.dactyl.fly | sh' },
  {
    id: 'apt',
    label: 'debian, ubuntu',
    note: LINUX,
    command: `sudo curl -fsSLo /etc/apt/sources.list.d/dactyl.sources https://get.dactyl.fly/dactyl.sources
sudo apt update && sudo apt install dactyl`,
  },
  {
    id: 'dnf',
    label: 'fedora',
    note: LINUX,
    command: `sudo curl -fsSLo /etc/yum.repos.d/dactyl.repo https://get.dactyl.fly/dactyl.repo
sudo dnf install dactyl`,
  },
  { id: 'nix', label: 'nix', note: LINUX, command: 'nix profile install github:matmanna/dactyl' },
  { id: 'macos', label: 'macos', note: 'apple silicon', command: 'curl -fsSL https://get.dactyl.fly | sh' },
  { id: 'windows', label: 'windows', note: 'x86_64', command: 'powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"' },
].filter((way) => !['macos', 'windows'].includes(way.id) || PUBLISHED.some((name) => name.startsWith(`${way.id}-`)));

const MISSING = BUILDS.filter((b) => !PUBLISHED.includes(`${b.system}-${b.arch}`)).map((b) => b.label);

export function InstallBlock() {
  const [system, setSystem] = useState('linux');
  const [copied, setCopied] = useState(false);
  const lang = useLang();

  useEffect(() => {
    const found = /windows/i.test(navigator.userAgent) ? 'windows' : /macintosh/i.test(navigator.userAgent) ? 'macos' : '';
    if (WAYS.some((way) => way.id === found)) setSystem(found);
  }, []);

  const { command, note } = WAYS.find((way) => way.id === system) ?? WAYS[0]!;

  async function copy() {
    await navigator.clipboard.writeText(command);
    document.dispatchEvent(new Event('copy'));
    document.dispatchEvent(new Event('dx-install-copied'));
    track('install command copied', { system });
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <figure className="dx-install not-prose">
      <div className="dx-install-bar">
        <span className="dx-install-title">{t(lang, 'install.title')}</span>
        <div className="dx-install-tabs" role="tablist" aria-label="system">
          {WAYS.map(({ id, label }) => (
            <button key={id} type="button" role="tab" aria-selected={id === system} onClick={() => setSystem(id)}>
              {label}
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
