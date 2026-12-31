'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

interface Props {
  title: string;
  alt: string;
  still: string;
  clip?: string;
  seconds?: number;
  width: number;
  height: number;
}

const TIMES = 2;

export function Clip({ title, alt, still, clip, seconds = 0, width, height }: Props) {
  const [playing, setPlaying] = useState(false);
  const [moving, setMoving] = useState<string | null>(null);
  const frame = useRef<HTMLDivElement>(null);
  const file = useRef<Blob | null>(null);
  const paused = useRef(false);
  const turn = useRef(0);
  const rest = useRef<ReturnType<typeof setTimeout>>(undefined);

  const stop = useCallback(() => {
    turn.current += 1;
    clearTimeout(rest.current);
    setPlaying(false);
    setMoving(null);
  }, []);

  const play = useCallback(async () => {
    if (!clip) return;
    const mine = ++turn.current;
    clearTimeout(rest.current);
    setPlaying(true);
    try {
      if (!file.current) {
        const answer = await fetch(clip);
        if (!answer.ok) throw new Error(String(answer.status));
        file.current = await answer.blob();
      }
      // an animated image starts at its first frame only under a new address
      if (mine === turn.current) setMoving(URL.createObjectURL(file.current));
    } catch {
      if (mine === turn.current) stop();
    }
  }, [clip, stop]);

  useEffect(() => {
    if (moving) return () => URL.revokeObjectURL(moving);
  }, [moving]);

  useEffect(() => {
    if (!clip || !frame.current) return;
    const still = matchMedia('(prefers-reduced-motion: reduce)');
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) stop();
        else if (!paused.current && !still.matches) void play();
      },
      { threshold: 0.6 },
    );
    seen.observe(frame.current);
    const changed = () => still.matches && stop();
    still.addEventListener('change', changed);
    return () => {
      seen.disconnect();
      still.removeEventListener('change', changed);
      stop();
    };
  }, [clip, play, stop]);

  return (
    <figure className="dx-clip not-prose">
      <div ref={frame}>
        <img src={still} alt={alt} width={width} height={height} loading="lazy" decoding="async" />
        {moving && (
          <img
            src={moving}
            alt=""
            width={width}
            height={height}
            onLoad={() => {
              clearTimeout(rest.current);
              rest.current = setTimeout(stop, seconds * TIMES * 1000);
            }}
            onError={stop}
          />
        )}
      </div>
      {clip && (
        <button
          type="button"
          aria-label={`${playing ? 'pause' : 'play'} ${title}`}
          onClick={() => {
            paused.current = playing;
            if (playing) stop();
            else void play();
          }}
        >
          <svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true">
            <path d={playing ? 'M3.5 2.5h3v11h-3zM9.5 2.5h3v11h-3z' : 'M4 2.2v11.6L13.5 8z'} />
          </svg>
          {playing ? 'pause' : 'play'}
        </button>
      )}
    </figure>
  );
}
