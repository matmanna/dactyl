'use client';

import { useEffect, useRef, useState, type AnimationEvent } from 'react';
import { usePathname } from 'fumadocs-core/framework';
import { useSidebar } from 'fumadocs-ui/components/sidebar/base';
import { track } from '@/lib/analytics';
import { repo, xProfile } from '@/lib/shared';
import { Mascot } from './mascot';

type Phase = 'off' | 'on' | 'leaving';

const WAIT = 10_000;
const NOTE = 'dx-star-note';
const STARRED = 'dx-starred';
const CARD = 'dx-copy-card';
const END_NOTE = 'dx-star-note-end';

// a browser that blocks storage could not remember an answer, so it reads as answered
function read(store: 'localStorage' | 'sessionStorage', key: string) {
  try {
    return window[store].getItem(key);
  } catch {
    return 'answered';
  }
}

function write(store: 'localStorage' | 'sessionStorage', key: string, value: string) {
  try {
    window[store].setItem(key, value);
  } catch {}
}

function endNote() {
  write('sessionStorage', NOTE, 'answered');
  document.dispatchEvent(new Event(END_NOTE));
}

function starred(from: 'card' | 'note' | 'icon') {
  track('star link clicked', { from });
  write('localStorage', STARRED, 'yes');
  endNote();
}

function Star({ size }: { size: number }) {
  return (
    <svg viewBox="0 0 16 16" width={size} height={size} stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true">
      <path d="M8 1.9l1.88 3.81 4.2.61-3.04 2.97.72 4.18L8 11.5l-3.76 1.97.72-4.18L1.92 6.32l4.2-.61z" />
    </svg>
  );
}

function usePhase() {
  const [phase, setPhase] = useState<Phase>('off');
  const leave = () => setPhase((now) => (now === 'on' ? 'leaving' : now));
  const motion = {
    'data-phase': phase,
    onAnimationEnd: (e: AnimationEvent) => {
      if (phase === 'leaving' && e.target === e.currentTarget) setPhase('off');
    },
  };
  return { phase, show: () => setPhase('on'), leave, motion };
}

export function StarNote() {
  const { mode, collapsed } = useSidebar();
  const pathname = usePathname();
  const { phase, show, leave, motion } = usePhase();

  useEffect(() => {
    const now = Date.now();
    const start = Number(read('sessionStorage', 'dx-visit-start')) || now;
    const first = read('sessionStorage', 'dx-visit-page') ?? pathname;
    write('sessionStorage', 'dx-visit-start', String(start));
    write('sessionStorage', 'dx-visit-page', first);
    if (mode !== 'full' || collapsed) return;

    const timer = setTimeout(
      () => {
        const seen = read('sessionStorage', NOTE);
        if (read('localStorage', STARRED) || seen === 'answered' || read('sessionStorage', CARD)) return;
        if (!seen) {
          write('sessionStorage', NOTE, 'shown');
          track('star note shown');
        }
        show();
      },
      first === pathname ? Math.max(600, start + WAIT - now) : 600,
    );
    return () => clearTimeout(timer);
  }, [pathname, mode, collapsed]);

  useEffect(() => {
    document.addEventListener(END_NOTE, leave);
    return () => document.removeEventListener(END_NOTE, leave);
  }, []);

  if (phase === 'off' || mode !== 'full') return null;
  return (
    <div className="dx-star" {...motion}>
      <a href={repo} target="_blank" rel="noreferrer noopener" onClick={() => starred('note')}>
        <Star size={20} />
        <strong>
          Star <u>Dactyl on GitHub</u>
        </strong>
        <span>It helps other people find it.</span>
      </a>
      <button
        type="button"
        aria-label="dismiss"
        onClick={() => {
          track('star note dismissed');
          endNote();
        }}
      >
        <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <path d="M4 4l8 8M12 4l-8 8" />
        </svg>
      </button>
      <i className="dx-star-caret" />
    </div>
  );
}

export function CopyCard() {
  const { phase, show, leave, motion } = usePhase();
  const card = useRef<HTMLDivElement>(null);
  const before = useRef<HTMLElement | null>(null);

  useEffect(() => {
    let shown = false;
    const copied = () => {
      if (shown || read('localStorage', CARD)) return;
      shown = true;
      before.current = document.activeElement === document.body ? null : (document.activeElement as HTMLElement | null);
      write('sessionStorage', CARD, 'shown');
      document.dispatchEvent(new Event(END_NOTE));
      track('copy card shown');
      show();
    };
    const clicked = (e: MouseEvent) => {
      if ((e.target as Element).closest(`a[aria-label="GitHub"][href="${repo}"]`)) starred('icon');
    };
    document.addEventListener('dx-install-copied', copied);
    document.addEventListener('click', clicked);
    return () => {
      document.removeEventListener('dx-install-copied', copied);
      document.removeEventListener('click', clicked);
    };
  }, []);

  function answer() {
    write('localStorage', CARD, 'answered');
    if (card.current?.contains(document.activeElement)) before.current?.focus({ preventScroll: true });
    leave();
  }

  function dismiss() {
    if (phase !== 'on') return;
    track('copy card dismissed');
    answer();
  }

  // on window, so the search dialog and others handle their escape first
  useEffect(() => {
    if (phase !== 'on') return;
    const escape = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      if (e.target === before.current || card.current?.contains(e.target as Node)) dismiss();
    };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [phase]);

  return (
    <div role="status">
      {phase !== 'off' && (
        <div ref={card} className="dx-copied" {...motion}>
          <div className="dx-copied-banner" aria-hidden="true">
            <Mascot size={64} />
          </div>
          <div className="dx-copied-text">
            <strong>Copied. Paste it in a terminal.</strong>
            <p>
              If the install gives you trouble, message{' '}
              <a href={xProfile} target="_blank" rel="noreferrer noopener" onClick={() => track('help link clicked', { to: 'x' })}>
                @matmanna on X
              </a>{' '}
              or{' '}
              <a href={`${repo}/issues/new`} target="_blank" rel="noreferrer noopener" onClick={() => track('help link clicked', { to: 'issue' })}>
                open an issue
              </a>
              . A star on GitHub is appreciated.
            </p>
          </div>
          <div className="dx-copied-actions">
            <button type="button" onClick={dismiss}>
              Dismiss
            </button>
            <a
              href={repo}
              target="_blank"
              rel="noreferrer noopener"
              onClick={() => {
                starred('card');
                answer();
              }}
            >
              <Star size={14} />
              Star on GitHub
            </a>
          </div>
        </div>
      )}
    </div>
  );
}
