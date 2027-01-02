'use client';

import { useEffect, useRef, useState, type AnimationEvent } from 'react';
import { usePathname } from 'fumadocs-core/framework';
import { useSidebar } from 'fumadocs-ui/components/sidebar/base';
import { track } from '@/lib/analytics';
import { repo, xProfile } from '@/lib/shared';
import { t } from '@/lib/i18n';
import { useLang } from '@/lib/use-lang';
import { Mascot, Peek } from './mascot';

type Phase = 'off' | 'on' | 'leaving';

const WAIT = 500;
const COUNTED = 'dx-star-note';
const CARD = 'dx-copy-card';
const END_NOTE = 'dx-star-note-end';

// kept until the page is loaded again
let answered = false;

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
  answered = true;
  document.dispatchEvent(new Event(END_NOTE));
}

function starred(from: 'card' | 'note' | 'icon' | 'bubble') {
  track('star link clicked', { from });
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

function StarLink({ from }: { from: 'note' | 'bubble' }) {
  const lang = useLang();
  return (
    <a href={repo} target="_blank" rel="noreferrer noopener" onClick={() => starred(from)}>
      <Star size={20} />
      <strong>
        {lang === 'en' ? (
          <>
            Star <u>Dactyl on GitHub</u>
          </>
        ) : (
          <u>{t(lang, 'star.title')}</u>
        )}
      </strong>
      <span>{t(lang, 'star.note')}</span>
    </a>
  );
}

function useNote(ready: boolean) {
  const pathname = usePathname();
  const { phase, show, leave, motion } = usePhase();

  useEffect(() => {
    if (!ready) return;

    const timer = setTimeout(() => {
      if (answered) return;
      if (!read('sessionStorage', COUNTED)) {
        write('sessionStorage', COUNTED, 'shown');
        track('star note shown');
      }
      show();
    }, WAIT);
    return () => clearTimeout(timer);
  }, [pathname, ready]);

  useEffect(() => {
    document.addEventListener(END_NOTE, leave);
    return () => document.removeEventListener(END_NOTE, leave);
  }, []);

  return { phase, motion };
}

function Dismiss() {
  return (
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
  );
}

export function StarNote() {
  const { mode, collapsed } = useSidebar();
  const { phase, motion } = useNote(mode === 'full' && !collapsed);

  if (phase === 'off' || mode !== 'full') return null;
  return (
    <div className="dx-star" {...motion}>
      <StarLink from="note" />
      <Dismiss />
      <i className="dx-star-caret" />
    </div>
  );
}

// a phone has no sidebar to put the note in
export function StarBubble() {
  const { mode } = useSidebar();
  const { phase, motion } = useNote(mode === 'drawer');

  if (phase === 'off' || mode !== 'drawer') return null;
  return (
    <div className="dx-say" data-phase={phase}>
      <Peek />
      <div className="dx-star" {...motion}>
        <StarLink from="bubble" />
        <Dismiss />
        <svg className="dx-say-tail" viewBox="0 0 26 17" width="26" height="17" aria-hidden="true">
          <path d="M8 0C8 7 5 12 1 15.5C10 15.5 18 10 22 0" />
        </svg>
      </div>
    </div>
  );
}

export function CopyCard() {
  const lang = useLang();
  const { phase, show, leave, motion } = usePhase();
  const card = useRef<HTMLDivElement>(null);
  const before = useRef<HTMLElement | null>(null);

  useEffect(() => {
    let shown = false;
    const copied = () => {
      if (shown || read('localStorage', CARD)) return;
      shown = true;
      before.current = document.activeElement === document.body ? null : (document.activeElement as HTMLElement | null);
      endNote();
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
            <strong>{t(lang, 'copied.title')}</strong>
            <p>
              {t(lang, 'copied.trouble')}{' '}
              <a href={xProfile} target="_blank" rel="noreferrer noopener" onClick={() => track('help link clicked', { to: 'x' })}>
                {t(lang, 'copied.x')}
              </a>{' '}
              {t(lang, 'copied.or')}{' '}
              <a href={`${repo}/issues/new`} target="_blank" rel="noreferrer noopener" onClick={() => track('help link clicked', { to: 'issue' })}>
                {t(lang, 'copied.issue')}
              </a>
              {t(lang, 'copied.after')}
            </p>
          </div>
          <div className="dx-copied-actions">
            <button type="button" onClick={dismiss}>
              {t(lang, 'copied.dismiss')}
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
              {t(lang, 'copied.star')}
            </a>
          </div>
        </div>
      )}
    </div>
  );
}
