'use client';

import { type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react';
import { t } from '@/lib/i18n';
import { useLang } from '@/lib/use-lang';
import { Deck, type Program } from './program-deck';
import { PROGRAMS, drawn } from './program-icons';
import { type Divider, type Rect, type Side, type Tree, insert, leaves, move, place, remove, setRatio, zoneAt, zoneRect } from './window-layout';

const LOOKS = [
  { id: 'dark', label: 'Dark', chrome: '#1E1F23', ground: '#17181B', ink: '#ECEDEF', accent: '#2F6FD6', glass: true },
  { id: 'charcoal', label: 'Charcoal', chrome: '#181818', ground: '#101010', ink: '#F5F5F5', accent: '#EDEDED', glass: true },
  { id: 'night', label: 'Night', chrome: '#151B26', ground: '#0F141C', ink: '#E6EAF2', accent: '#58BBD8' },
  { id: 'mocha', label: 'Mocha', chrome: '#1E1E2E', ground: '#181825', ink: '#CDD6F4', accent: '#B4BEFE' },
  { id: 'light', label: 'Light', chrome: '#F3F3F5', ground: '#FFFFFF', ink: '#1B1C20', accent: '#2563D9', glass: true },
];
const hasGlass = (id: string) => Boolean(LOOKS.find((l) => l.id === id)?.glass);

type Kind = 'tests' | 'git' | 'server' | 'agent' | 'notes' | 'shell';
type Pane = { kind: Kind; name: string; path: string; status?: 'blocked' | 'working' | 'done'; denied?: boolean; seen?: boolean; lines?: [string, string][] };
// one tab. tabs with the same session belong together
type Tab = { id: string; session: string; name: string; path: string; tree: Tree | null; focus: string; zoom: boolean; machine?: string };
type State = { tabs: Tab[]; panes: Record<string, Pane>; active: string; next: number };
type Drag = { id: string; x: number; y: number; target?: string; zone?: Side | 'center'; session?: string };

const START: State = {
  active: 'api',
  next: 1,
  tabs: [
    { id: 'api', session: 'api', name: 'api', path: '~/code/api', tree: { dir: 'row', ratio: 0.52, a: 'tests', b: 'git' }, focus: 'git', zoom: false },
    { id: 'web', session: 'web', name: 'web', path: '~/code/web', tree: { dir: 'row', ratio: 0.6, a: 'agent', b: 'server' }, focus: 'agent', zoom: false },
    { id: 'web2', session: 'web', name: 'web', path: '~/code/web', tree: 'webshell', focus: 'webshell', zoom: false },
    { id: 'notes', session: 'notes', name: 'notes', path: '~/code/notes', tree: 'notes', focus: 'notes', zoom: false },
    { id: 'scratch', session: 'scratch', name: 'scratch', path: '~', tree: 'shell', focus: 'shell', zoom: false },
    { id: 'staging', session: 'staging', name: 'staging', path: '~/api', tree: 'remote', focus: 'remote', zoom: false, machine: 'atlas' },
  ],
  panes: {
    tests: { kind: 'tests', name: 'tests.sh', path: '~/code/api' },
    git: { kind: 'git', name: 'Git', path: '~/code/api' },
    agent: { kind: 'agent', name: 'claude', path: '~/code/web', status: 'blocked' },
    server: { kind: 'server', name: 'pnpm dev', path: '~/code/web' },
    webshell: { kind: 'shell', name: 'zsh', path: '~/code/web', lines: [] },
    notes: { kind: 'notes', name: 'today.md', path: '~/code/notes' },
    shell: { kind: 'shell', name: 'zsh', path: '~', lines: [] },
    remote: { kind: 'shell', name: 'zsh', path: '~/api', lines: [['./serve --port 8080 &', 'listening on port 8080']] },
  },
};
const PORTS: Record<string, { port: number; name: string }> = { server: { port: 5173, name: 'node' }, remote: { port: 8080, name: 'serve' } };
const MAX_PANES = 6;
const PROGRAM: Record<Kind, Program> = { tests: 'pnpm', server: 'pnpm', git: 'git', agent: 'agent', notes: 'notes', shell: 'shell' };

const pct = (r: Rect): CSSProperties => ({ left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` });
// both layouts go out with the markup and css picks one, so a phone is stacked from the first paint
const either = (wide: Rect, tall: Rect) =>
  Object.fromEntries(
    [wide, tall].flatMap((r, i) => [['l', r.x], ['t', r.y], ['w', r.w], ['h', r.h]].map(([k, v]) => [`--${i ? 'n' : ''}${k}`, `${(v as number) * 100}%`])),
  ) as CSSProperties;
const line = (d: Divider): Rect => (d.dir === 'row' ? { ...d, x: d.x + d.w * d.ratio, w: 0 } : { ...d, y: d.y + d.h * d.ratio, h: 0 });
const FULL: Rect = { x: 0, y: 0, w: 1, h: 1 };

const GLYPHS = {
  sidebar: 'M3.5 2h9a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zM5.5 2v12',
  chevron: 'M4 6l4 4 4-4',
  splitRight: 'M3.5 2.5h9a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2zM8 2.5v11',
  splitDown: 'M3.5 2.5h9a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2zM1.5 8h13',
  zoom: 'M6 2.5H2.5V6M10 2.5h3.5V6M6 13.5H2.5V10M10 13.5h3.5V10',
  unzoom: 'M2.5 6H6V2.5M13.5 6H10V2.5M2.5 10H6v3.5M13.5 10H10v3.5',
  plug: 'M8 14.5v-3M6 5.5v-4M10 5.5v-4M12 5.5v3a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-3z',
  server: 'M3.5 2.5h9a1 1 0 0 1 1 1v3h-11v-3a1 1 0 0 1 1-1zM2.5 9.5h11v3a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1zM5 4.5h.01M5 11.5h.01',
  grip: 'M2.5 5.5h.01M8 5.5h.01M13.5 5.5h.01M2.5 11h.01M8 11h.01M13.5 11h.01',
  dots: 'M3.5 8h.01M8 8h.01M12.5 8h.01',
  plus: 'M8 3v10M3 8h10',
  close: 'M4 4l8 8M12 4l-8 8',
  check: 'm3.5 8.5 3 3 6-7',
  search: 'M11.5 7a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0zM10.5 10.5 14 14',
  eye: 'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8zM10 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0z',
  sun: 'M11 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM8 1.5V3M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M12.6 3.4l-1 1M4.4 11.6l-1 1',
  moon: 'M13.5 9.5A6 6 0 0 1 6.5 2.5a6 6 0 1 0 7 7z',
  desktop: 'M4 3h8a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM2 8h12',
};

function Icon({ name, size = 16 }: { name: keyof typeof GLYPHS; size?: number }) {
  return (
    <svg viewBox="0 0 16 16" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={name === 'dots' ? 2.4 : name === 'grip' ? 2.4 : 1.5} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={GLYPHS[name]} />
    </svg>
  );
}

function Eye({ dot }: { dot: boolean }) {
  const id = useId().replace(/[^\w-]/g, '');
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" overflow="visible" aria-hidden="true">
      <mask id={id} maskUnits="userSpaceOnUse" x="0" y="0" width="16" height="16">
        <rect width="16" height="16" fill="#fff" stroke="none" />
        {dot && <circle cx="13.5" cy="3.5" r="5.5" fill="#000" stroke="none" />}
      </mask>
      <path d={GLYPHS.eye} mask={`url(#${id})`} />
      {dot && <circle cx="13.5" cy="3.5" r="3.5" fill="var(--blocked)" stroke="none" />}
    </svg>
  );
}

function Logo({ kind }: { kind: Kind }) {
  return (
    <svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" aria-hidden="true">
      <path {...drawn(PROGRAMS[PROGRAM[kind]], 'currentColor')} />
    </svg>
  );
}

function Mark({ status }: { status?: Pane['status'] }) {
  if (!status) return null;
  const label = { blocked: 'needs you', working: 'working', done: 'done' }[status];
  return (
    <span className="pg-mark" data-s={status} role="img" aria-label={label}>
      {status === 'working' && (
        <>
          <i />
          <i />
          <i />
        </>
      )}
    </span>
  );
}

const T = ({ c, children }: { c: string; children: ReactNode }) => <span className={`pg-${c}`}>{children}</span>;

function Tests() {
  return (
    <pre>
      <T c="dim">%</T> pnpm test{'\n\n'}
      {[['cart/total', 12], ['cart/coupon', 8], ['orders/create', 21], ['orders/refund', 9], ['auth/session', 14]].map(([f, n]) => (
        <span key={f}>
          <T c="green">✓</T> src/{f}.test.ts <T c="dim">({n} tests)</T>
          {'\n'}
        </span>
      ))}
      {'\n'}Tests <T c="green">64 passed</T> (64){'\n\n'}
      <T c="cyan">waiting for file changes...</T>
    </pre>
  );
}

function Git() {
  return (
    <pre>
      <T c="dim">%</T> git log --oneline{'\n'}
      <T c="yellow">8f2c1ab</T> refund partial orders{'\n'}
      <T c="yellow">41d09ce</T> coupon stacking, with tests{'\n'}
      <T c="yellow">c7730e5</T> session cookies last 30 days{'\n'}
      <T c="yellow">0be91f4</T> move totals out of the cart view{'\n\n'}
      <T c="dim">%</T> git status{'\n'}On branch <T c="green">refunds</T>
      {'\n'}nothing to commit, working tree clean
    </pre>
  );
}

function Agent({ pane, answer }: { pane: Pane; answer: (yes: boolean) => void }) {
  return (
    <>
      <pre>
        <T c="dim">&gt;</T> put the cart totals in one helper{'\n\n'}
        Read src/cart/view.tsx{'\n'}
        Edited src/cart/total.ts <T c="green">+18</T> <T c="red">-31</T>
        {'\n'}
      </pre>
      {pane.status === 'blocked' && (
        <div className="pg-ask">
          <p>Run pnpm test?</p>
          <button type="button" className="pg-solid" onClick={() => answer(true)}>
            Allow
          </button>
          <button type="button" onClick={() => answer(false)}>
            Deny
          </button>
        </div>
      )}
      <pre aria-live="polite">
        {pane.status === 'working' && <T c="cyan">Running pnpm test...</T>}
        {pane.status === 'done' && (
          <>
            <T c="green">✓</T> 38 tests passed{'\n'}Totals now come from one helper.
          </>
        )}
        {pane.denied && 'Stopped. The edit is kept, the tests were not run.'}
      </pre>
    </>
  );
}

function Shell({ pane, enter }: { pane: Pane; enter: (line: string) => void }) {
  const [text, setText] = useState('');
  const end = useRef<HTMLFormElement>(null);
  const count = pane.lines?.length ?? 0;
  useEffect(() => {
    const box = end.current?.closest('.pg-body');
    if (box && count) box.scrollTop = box.scrollHeight;
  }, [count]);
  return (
    <>
      <pre>
        {pane.lines?.map(([line, out], i) => (
          <span key={i}>
            <T c="dim">%</T> {line}
            {'\n'}
            {out && `${out}\n`}
          </span>
        ))}
      </pre>
      <form
        ref={end}
        onSubmit={(e) => {
          e.preventDefault();
          enter(text);
          setText('');
        }}
      >
        <T c="dim">%</T>
        <input value={text} onChange={(e) => setText(e.target.value)} aria-label="Shell" placeholder={count ? '' : 'try help'} autoComplete="off" autoCapitalize="off" spellCheck={false} />
      </form>
    </>
  );
}

const STATIC: Partial<Record<Kind, ReactNode>> = {
  tests: <Tests />,
  git: <Git />,
  server: (
    <pre>
      <T c="dim">%</T> pnpm dev{'\n\n'}
      <T c="green">ready</T> in 412 ms{'\n\n'}local <T c="cyan">http://localhost:5173/</T>
    </pre>
  ),
  notes: (
    <pre>
      <T c="cyan"># today</T>
      {'\n\n'}- [x] refund partial orders{'\n'}- [ ] cart totals in one helper{'\n'}- [ ] reply about the invoice export
    </pre>
  ),
};

function run(line: string, pane: Pane) {
  const [cmd, ...rest] = line.trim().split(/\s+/);
  const arg = rest.join(' ');
  if (!cmd) return '';
  if (cmd === 'help') return 'help  ls  pwd  echo  git status  theme NAME  clear  exit';
  if (cmd === 'ls') return pane.path === '~' ? 'code  notes.txt' : 'README.md  package.json  src';
  if (cmd === 'pwd') return pane.path.replace('~', '/home/you');
  if (cmd === 'echo') return arg;
  if (line.trim() === 'git status') return pane.path === '~' ? 'fatal: not a git repository' : 'nothing to commit, working tree clean';
  return `zsh: command not found: ${cmd}`;
}

function Palette({ commands, close }: { commands: [string, () => void][]; close: () => void }) {
  const [text, setText] = useState('');
  const [at, setAt] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => input.current?.focus({ preventScroll: true }), []);
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const found = commands.filter(([name]) => words.every((w) => name.toLowerCase().includes(w)));
  const pick = (act?: () => void) => {
    if (!act) return;
    close();
    act();
  };
  const step = (by: number) => {
    const next = (at + by + found.length) % Math.max(1, found.length);
    setAt(next);
    const row = list.current?.children[next] as HTMLElement | undefined;
    if (row && list.current) list.current.scrollTop = row.offsetTop - list.current.clientHeight / 2;
  };
  return (
    <div className="pg-popup pg-palette" role="dialog" aria-label="Command palette">
      <div className="pg-find">
        <Icon name="search" size={14} />
        <input
          ref={input}
          value={text}
          placeholder="Search commands"
          aria-label="Search commands"
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            setText(e.target.value);
            setAt(0);
          }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') step(1);
            else if (e.key === 'ArrowUp') step(-1);
            else if (e.key === 'Enter') pick(found[at]?.[1]);
            else if (e.key === 'Escape') close();
            else return;
            e.preventDefault();
          }}
        />
      </div>
      <div ref={list} className="pg-found">
        {found.map(([name, act], i) => (
          <button key={name} type="button" tabIndex={-1} data-on={i === at} onPointerMove={() => setAt(i)} onClick={() => pick(act)}>
            {name}
          </button>
        ))}
        {!found.length && <p>No matches</p>}
      </div>
    </div>
  );
}

// on a phone the open sidebar covers the panes
const wide = () => !matchMedia('(max-width: 640px)').matches;

export function Looks() {
  const lang = useLang();
  const [look, setLook] = useState('dark');
  const [glass, setGlass] = useState(false);
  const [state, setState] = useState(START);
  const [side, setSide] = useState<boolean | null>(null);
  const [menu, setMenu] = useState<{ pane?: string; x: number; y: number } | null>(null);
  const [popup, setPopup] = useState<'palette' | 'activity' | 'ports' | null>(null);
  const [forwards, setForwards] = useState<string[]>([]);
  const [copied, setCopied] = useState<string | null>(null);
  const [activity, setActivity] = useState(false);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [resizing, setResizing] = useState(false);
  const [narrow, setNarrow] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLDivElement>(null);
  const press = useRef<{ id: string; x: number; y: number } | null>(null);
  // the drop can come before the last move has rendered
  const latest = useRef<Drag | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    const html = document.documentElement;
    let dark = html.classList.contains('dark');
    if (!dark) setLook('light');
    const themed = new MutationObserver(() => {
      const now = html.classList.contains('dark');
      if (now === dark) return;
      dark = now;
      setLook((look) => (now ? (look === 'light' ? 'dark' : look) : 'light'));
    });
    themed.observe(html, { attributes: true, attributeFilter: ['class'] });
    setSide(wide());
    const watch = new ResizeObserver(([entry]) => setNarrow((entry?.contentRect.width ?? 999) < 560));
    if (root.current) watch.observe(root.current);
    // the browser keeps restyling the bouncing tiles every frame after the window scrolls out of view
    const seen = new IntersectionObserver(([entry]) => root.current?.toggleAttribute('data-away', !entry?.isIntersecting));
    if (root.current) seen.observe(root.current);
    return () => {
      themed.disconnect();
      watch.disconnect();
      seen.disconnect();
      clearTimeout(timer.current);
    };
  }, []);

  useEffect(() => {
    if (!popup) return;
    const away = (e: Event) => {
      if (!(e.target as Element).closest?.('.pg-popup, [data-popup]')) setPopup(null);
    };
    document.addEventListener('pointerdown', away);
    return () => document.removeEventListener('pointerdown', away);
  }, [popup]);

  useEffect(() => {
    if (!menu) return;
    root.current?.querySelector<HTMLElement>('.pg-menu button')?.focus({ preventScroll: true });
    const away = (e: Event) => {
      if (!(e.target as Element).closest?.('.pg-menu')) setMenu(null);
    };
    document.addEventListener('pointerdown', away);
    return () => document.removeEventListener('pointerdown', away);
  }, [menu]);

  const session = state.tabs.find((s) => s.id === state.active);
  const sidebar = side ?? true;
  const zoomed = session?.zoom ? session.focus : null;
  const groups = state.tabs
    .filter((s, i, all) => all.findIndex((o) => o.session === s.session) === i)
    .sort((a, b) => Number(Boolean(a.machine)) - Number(Boolean(b.machine)));
  const tabsOf = (id?: string) => state.tabs.filter((s) => s.session === id);
  // the selected pane comes first, then a program that needs you
  const programsOf = (...tabs: Tab[]) => {
    const rank = (tab: Tab, id: string) => tab.id === state.active && tab.focus === id ? -1 : (state.panes[id]?.status === 'blocked' ? 0 : state.panes[id]?.status === 'done' ? 1 : tab.id === state.active ? 2 : 3) + (tab.focus === id ? 0 : 0.5);
    const ids = tabs.flatMap((tab) => leaves(tab.tree).map((id) => ({ id, at: rank(tab, id) })));
    return [...new Set(ids.sort((a, b) => a.at - b.at).map(({ id }) => PROGRAM[state.panes[id]?.kind ?? 'shell']))];
  };
  const dotOf = (...tabs: Tab[]) => ({ blocked: 'var(--blocked)', done: 'var(--accent)', working: undefined })[statusOf(...tabs) ?? 'working'];
  const label = (s: Tab) => state.panes[s.focus]?.name ?? s.name;
  const statusOf = (...tabs: Tab[]) => {
    const found = tabs.flatMap((s) => leaves(s.tree).map((id) => (state.panes[id]?.seen ? undefined : state.panes[id]?.status)));
    return (['blocked', 'working', 'done'] as const).find((x) => found.includes(x));
  };
  const agents = state.tabs.flatMap((s) => leaves(s.tree).flatMap((id) => (state.panes[id]?.status && !state.panes[id]?.seen ? [{ id, tab: s, pane: state.panes[id]! }] : [])));
  const waiting = agents.filter((a) => a.pane.status === 'blocked').length;
  const across = place(session?.tree ?? null);
  const stacked = place(session?.tree ?? null, true);
  const { panes: rects, dividers } = narrow ? stacked : across;
  const count = leaves(session?.tree ?? null).length;

  const pickLook = (id: string) => {
    setLook(id);
    if (!hasGlass(id)) setGlass(false);
  };
  const toggleGlass = (on: boolean) => {
    if (on && !hasGlass(look)) setLook('dark');
    setGlass(on);
  };

  const editSession = (id: string, change: (s: Tab) => Tab) =>
    setState((st) => ({ ...st, tabs: st.tabs.map((s) => (s.id === id ? change(s) : s)) }));
  const editPane = (id: string, change: (p: Pane) => Pane) =>
    setState((st) => (st.panes[id] ? { ...st, panes: { ...st.panes, [id]: change(st.panes[id]!) } } : st));
  const focus = (id: string) => session && session.focus !== id && editSession(session.id, (s) => ({ ...s, focus: id }));

  // a finished agent stops asking once its pane has been looked at
  const see = (id: string) => state.panes[id]?.status === 'done' && !state.panes[id]?.seen && editPane(id, (p) => ({ ...p, seen: true }));

  const shut = () => {
    setMenu(null);
    setPopup(null);
    if (narrow) setSide(false);
  };

  const show = (id: string) => {
    setState((st) => ({ ...st, active: id }));
    see(state.tabs.find((s) => s.id === id)?.focus ?? '');
    shut();
  };

  const open = (st: State, from?: Tab): State => {
    const id = `new${st.next}`;
    const { session: of, name, path, machine }: Pick<Tab, 'session' | 'name' | 'path' | 'machine'> = from ?? { session: id, name: `session ${st.next}`, path: '~' };
    return {
      next: st.next + 1,
      active: id,
      tabs: [...st.tabs, { id, session: of, name, path, tree: id, focus: id, zoom: false, machine }],
      panes: { ...st.panes, [id]: { kind: 'shell', name: 'zsh', path, lines: [] } },
    };
  };
  const newSession = () => {
    setState((st) => open(st));
    shut();
  };
  const newTab = () => {
    setState((st) => open(st, st.tabs.find((s) => s.id === st.active)));
    shut();
  };

  const split = (target: string, to: Side) =>
    setState((st) => {
      const id = `new${st.next}`;
      return {
        ...st,
        next: st.next + 1,
        panes: { ...st.panes, [id]: { kind: 'shell', name: 'zsh', path: st.panes[target]?.path ?? '~', lines: [] } },
        tabs: st.tabs.map((s) => (s.id === st.active ? { ...s, tree: insert(s.tree, target, to, id), focus: id, zoom: false } : s)),
      };
    });

  // a tab ends with its last pane, a session with its last tab
  const without = (st: State, id: string): State => {
    const was = st.tabs.find((s) => s.id === st.active);
    const tabs = st.tabs
      .map((s) => {
        if (!leaves(s.tree).includes(id)) return s;
        const tree = remove(s.tree, id);
        return { ...s, tree, zoom: false, focus: s.focus === id ? (leaves(tree)[0] ?? '') : s.focus };
      })
      .filter((s) => s.tree !== null);
    const next = tabs.find((s) => s.id === st.active) ?? tabs.find((s) => s.session === was?.session) ?? tabs[0];
    return { ...st, tabs, active: next?.id ?? '' };
  };
  const closeTab = (tab: Tab) => setState((st) => leaves(tab.tree).reduce(without, st));
  const close = (id: string) =>
    setState((st) => {
      const { [id]: _, ...panes } = st.panes;
      return without({ ...st, panes }, id);
    });

  const answer = (id: string, yes: boolean) => {
    editPane(id, (p) => ({ ...p, status: yes ? 'working' : undefined, denied: !yes }));
    if (yes) timer.current = setTimeout(() => editPane(id, (p) => ({ ...p, status: 'done' })), 2200);
  };

  const enter = (id: string, line: string) => {
    const word = line.trim();
    if (word === 'exit') return close(id);
    const theme = /^theme (\w+)$/.exec(word)?.[1]?.toLowerCase();
    const known = LOOKS.some((l) => l.id === theme);
    if (theme && known) pickLook(theme);
    editPane(id, (p) => ({
      ...p,
      lines: word === 'clear' ? [] : [...(p.lines ?? []), [line, theme ? (known ? '' : `themes: ${LOOKS.map((l) => l.id).join('  ')}`) : run(line, p)] as [string, string]].slice(-40),
    }));
  };

  const at = (e: PointerEvent) => {
    const box = area.current!.getBoundingClientRect();
    return { x: (e.clientX - box.left) / box.width, y: (e.clientY - box.top) / box.height };
  };

  const headDown = (e: PointerEvent, id: string) => {
    if (e.button !== 0 || (e.target as Element).closest('button, input')) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    press.current = { id, x: e.clientX, y: e.clientY };
  };
  const headMove = (e: PointerEvent) => {
    const from = press.current;
    if (!from || (!latest.current && Math.hypot(e.clientX - from.x, e.clientY - from.y) < 5)) return;
    const box = root.current!.getBoundingClientRect();
    const next: Drag = { id: from.id, x: e.clientX - box.left, y: e.clientY - box.top };
    const { x, y } = at(e);
    const over = zoomed ? undefined : Object.entries(rects).find(([, r]) => x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h);
    const row = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-session]')?.dataset.session;
    if (row && row !== state.active) next.session = row;
    else if (over && over[0] !== from.id) Object.assign(next, { target: over[0], zone: zoneAt(over[1], x, y, narrow) });
    latest.current = next;
    setDrag(next);
  };
  const headUp = (e: PointerEvent) => {
    press.current = null;
    const dropped = latest.current;
    latest.current = null;
    if (!dropped) return;
    setDrag(null);
    if (e.type === 'pointercancel') return;
    const { id, target, zone, session: to } = dropped;
    if (target && zone && session?.tree) {
      const tree = move(session.tree, id, target, zone);
      editSession(session.id, (s) => ({ ...s, tree, focus: id }));
    } else if (to) {
      setState((st) => {
        const dest = st.tabs.find((s) => s.id === to);
        if (!dest || leaves(dest.tree).length >= MAX_PANES) return st;
        const left = without(st, id);
        return {
          ...left,
          active: to,
          tabs: left.tabs.map((s) => (s.id === to ? { ...s, tree: insert(s.tree, s.focus, 'right', id), focus: id, zoom: false } : s)),
        };
      });
    }
  };

  const setSplit = (path: string, ratio: number) => session?.tree && editSession(session.id, (s) => ({ ...s, tree: setRatio(s.tree!, path, ratio) }));
  const pull = (e: PointerEvent, d: Divider) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const { x, y } = at(e);
    setSplit(d.path, d.dir === 'row' ? (x - d.x) / d.w : (y - d.y) / d.h);
  };
  const nudge = (e: KeyboardEvent, d: Divider) => {
    const step = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
    if (!step) return;
    e.preventDefault();
    setSplit(d.path, d.ratio + step * 0.04);
  };

  const openMenu = (el: HTMLElement, pane?: string) => {
    if (menu && menu.pane === pane) return setMenu(null);
    setPopup(null);
    const box = root.current!.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    const height = pane ? 196 : 52 + groups.length * 32 + new Set(groups.map((s) => s.machine)).size * 28;
    opener.current = el;
    setMenu({
      pane,
      x: Math.max(8, Math.min(pane ? b.right - box.left - 184 : b.left - box.left, box.width - 192)),
      y: Math.max(8, Math.min(b.bottom - box.top + 4, box.height - height - 8)),
    });
  };
  const menuKeys = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === 'Escape' || e.key === 'Tab') {
      setMenu(null);
      opener.current?.focus({ preventScroll: true });
      if (e.key === 'Escape') e.preventDefault();
      return;
    }
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const items = [...e.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled)')];
    items[(items.indexOf(document.activeElement as HTMLElement) + step + items.length) % items.length]?.focus({ preventScroll: true });
  };
  const item = (label: string, act: () => void, disabled = false) => (
    <button
      key={label}
      type="button"
      role="menuitem"
      disabled={disabled}
      onClick={() => {
        setMenu(null);
        act();
      }}
    >
      {label}
    </button>
  );

  const under = drag?.target ? rects[drag.target] : undefined;
  const drop = under && drag?.zone ? zoneRect(under, drag.zone) : null;
  const changed = state !== START || (side !== null && side !== wide()) || activity;

  const flip = () => pickLook(look === 'light' ? 'dark' : 'light');
  const focused = session?.focus ?? '';
  const commands: [string, () => void][] = [
    ...(session
      ? ([
          ['New tab', newTab],
          ...(count < MAX_PANES ? [['Split pane right', () => split(focused, 'right')], ['Split pane down', () => split(focused, 'bottom')]] : []),
          ...(count > 1 ? [[zoomed ? 'Unzoom pane' : 'Zoom pane', () => editSession(session.id, (s) => ({ ...s, zoom: !s.zoom }))]] : []),
          ['Rename pane', () => setRenaming(focused)],
          ['Close pane', () => close(focused)],
        ] as [string, () => void][])
      : []),
    ['New session', newSession],
    ...groups.filter((s) => s.session !== session?.session).map((s): [string, () => void] => [`Go to ${s.name}`, () => show(s.id)]),
    ['Toggle sidebar', () => setSide(!sidebar)],
    ...LOOKS.filter((l) => l.id !== look).map((l): [string, () => void] => [`Theme: ${l.label}`, () => pickLook(l.id)]),
    [glass ? 'Turn glass off' : 'Turn glass on', () => toggleGlass(!glass)],
  ];

  const cards = (
    <div className="pg-cards">
      {(['blocked', 'working', 'done'] as const).map((key) => {
        const list = agents.filter((a) => a.pane.status === key);
        return list.length ? (
          <section key={key}>
            <h4>{{ blocked: 'Needs you', working: 'Working', done: 'Done' }[key]}</h4>
            {list.map(({ id, tab, pane }) => (
              <button
                key={id}
                type="button"
                className="pg-card"
                onClick={() => {
                  editSession(tab.id, (s) => ({ ...s, focus: id }));
                  show(tab.id);
                  see(id);
                }}
              >
                <Deck size={24} programs={[PROGRAM[pane.kind]]} dot={{ blocked: 'var(--blocked)', done: 'var(--accent)', working: undefined }[key]} />
                <span>
                  {pane.name}
                  <small>{tab.name}</small>
                  <em>{{ blocked: 'Run pnpm test?', working: 'Running pnpm test', done: '38 tests passed' }[key]}</em>
                </span>
                {key === 'working' && <Mark status="working" />}
              </button>
            ))}
          </section>
        ) : null;
      })}
      {!agents.length && <p>Nothing needs you.</p>}
    </div>
  );
  const listening = tabsOf(session?.session).flatMap((tab) => leaves(tab.tree).filter((id) => PORTS[id]));
  const copy = (address: string) => {
    void navigator.clipboard?.writeText(address).then(
      () => setCopied(address),
      () => setCopied(null),
    );
  };
  const copyButton = (address: string) => (
    <button type="button" onClick={() => copy(address)}>
      {copied === address ? 'Copied' : 'Copy'}
    </button>
  );
  const ports = (
    <div className="pg-popup pg-ports" role="dialog" aria-label="Ports">
      <header>
        <strong>Ports</strong>
        <small>{session?.machine ?? 'This computer'}</small>
      </header>
      {!listening.length && <p>No ports listening in this session</p>}
      {listening.map((id) => {
        const { port, name } = PORTS[id]!;
        return (
          <div key={id}>
            <strong>{port}</strong>
            <span>{name}</span>
            {!session?.machine ? (
              copyButton(`localhost:${port}`)
            ) : forwards.includes(id) ? (
              <small>localhost:{port}</small>
            ) : (
              <button type="button" onClick={() => setForwards([...forwards, id])}>
                Forward
              </button>
            )}
          </div>
        );
      })}
      {forwards.length > 0 && (
        <section>
          <h4>Forwards</h4>
          {forwards.map((id) => {
            const address = `localhost:${PORTS[id]!.port}`;
            return (
              <div key={id}>
                <strong>{address}</strong>
                <span>{`-> atlas:${PORTS[id]!.port}`}</span>
                {copyButton(address)}
                <button type="button" onClick={() => setForwards(forwards.filter((f) => f !== id))}>
                  Stop
                </button>
              </div>
            );
          })}
        </section>
      )}
    </div>
  );
  const paletteButton = (
    <button
      type="button"
      className="pg-icon"
      data-popup
      aria-label="Command palette"
      title="Command palette"
      aria-expanded={popup === 'palette'}
      onClick={() => setPopup(popup === 'palette' ? null : 'palette')}
    >
      <Icon name="search" />
    </button>
  );

  return (
    <figure className="dx-looks not-prose">
      <div ref={root} className="pg" data-look={look} data-glass={glass} data-dragging={Boolean(drag)} data-live={resizing} role="group" aria-label="A Dactyl window you can try">
        {sidebar && (
          <nav className="pg-side" data-auto={side === null} aria-label="Sessions">
            <div className="pg-side-head">
              <Icon name="desktop" />
              <span>studio</span>
              <button type="button" className="pg-icon" aria-label="New session" onClick={newSession}>
                <Icon name="plus" />
              </button>
            </div>
            <div className="pg-side-list">
              {activity
                ? cards
                : groups.map((s, i) => {
                    const tabs = tabsOf(s.session);
                    const here = s.session === session?.session;
                    return (
                      <div key={s.session}>
                        {s.machine && s.machine !== groups[i - 1]?.machine && (
                          <div className="pg-side-head">
                            <Icon name="server" />
                            <span>{s.machine}</span>
                          </div>
                        )}
                        <button type="button" className="pg-row" data-session={here ? state.active : s.id} data-drop={!here && drag?.session === s.id} aria-current={here && tabs.length === 1} onClick={() => show(here ? state.active : s.id)}>
                          <Deck stacked bounce size={24} programs={programsOf(...tabs)} dot={dotOf(...tabs)} />
                          <span>{s.name}</span>
                          {statusOf(...tabs) === 'blocked' ? <small className="pg-needs">Needs permission: run pnpm test</small> : <small>{s.path}</small>}
                          {statusOf(...tabs) === 'working' && <Mark status="working" />}
                        </button>
                        {here &&
                          tabs.length > 1 &&
                          tabs.map((tab) => (
                            <button key={tab.id} type="button" className="pg-row pg-sub" data-session={tab.id} data-drop={drag?.session === tab.id} aria-current={tab.id === state.active} onClick={() => show(tab.id)}>
                              <Deck stacked size={18} programs={programsOf(tab)} dot={dotOf(tab)} />
                              <span>{label(tab)}</span>
                              {statusOf(tab) === 'working' && <Mark status="working" />}
                            </button>
                          ))}
                      </div>
                    );
                  })}
            </div>
            <div className="pg-foot">
              <button type="button" className="pg-icon" aria-label={look === 'light' ? 'Dark mode' : 'Light mode'} title={look === 'light' ? 'Dark mode' : 'Light mode'} onClick={flip}>
                <Icon name={look === 'light' ? 'moon' : 'sun'} />
              </button>
              {paletteButton}
              <button type="button" className="pg-icon" aria-label="Activity" title="Activity" aria-pressed={activity} onClick={() => setActivity(!activity)}>
                <Eye dot={waiting > 0} />
              </button>
            </div>
          </nav>
        )}
        <div className="pg-work">
          <div className="pg-bar">
            <button type="button" className="pg-icon" aria-label="Sidebar" aria-pressed={sidebar} onClick={() => setSide(!sidebar)}>
              <Icon name="sidebar" />
            </button>
            <button type="button" className="pg-switch" aria-haspopup="menu" onPointerDown={(e) => e.stopPropagation()} onClick={(e) => openMenu(e.currentTarget)}>
              <Icon name={session?.machine ? 'server' : 'desktop'} />
              <span>
                {session?.name ?? 'session'}
                <small>{session?.machine ?? 'This computer'}</small>
              </span>
              <Icon name="chevron" size={12} />
            </button>
            <div className="pg-tabs">
              {(!sidebar || activity) &&
                tabsOf(session?.session).map((tab) => (
                  <div key={tab.id} className="pg-tab" data-session={tab.id} data-drop={drag?.session === tab.id} data-on={tab.id === state.active}>
                    <button type="button" aria-current={tab.id === state.active} onClick={() => show(tab.id)}>
                      <Deck bounce size={20} programs={programsOf(tab)} dot={dotOf(tab)} />
                      {label(tab)}
                      {statusOf(tab) === 'working' && <Mark status="working" />}
                    </button>
                    <button type="button" className="pg-x" aria-label={`Close ${label(tab)}`} onClick={() => closeTab(tab)}>
                      <Icon name="close" size={11} />
                    </button>
                  </div>
                ))}
              {session && (
                <button type="button" className="pg-icon" aria-label="New tab" title="New tab" onClick={newTab}>
                  <Icon name="plus" />
                </button>
              )}
            </div>
            {(!sidebar || side === null) && (
              <span className="pg-away" data-auto={side === null}>
                <button
                  type="button"
                  className="pg-icon"
                  data-popup
                  aria-label={waiting ? `Activity, ${waiting} waiting on you` : 'Activity'}
                  title="Activity"
                  aria-expanded={popup === 'activity'}
                  onClick={() => setPopup(popup === 'activity' ? null : 'activity')}
                >
                  <Eye dot={waiting > 0} />
                </button>
                {paletteButton}
              </span>
            )}
            <button type="button" className="pg-icon" data-popup aria-label="Ports" title="Ports" aria-expanded={popup === 'ports'} onClick={() => setPopup(popup === 'ports' ? null : 'ports')}>
              <Icon name="plug" />
            </button>
          </div>
          <div ref={area} className="pg-panes">
            {!session && (
              <div className="pg-empty">
                <p>No sessions open</p>
                <button type="button" className="pg-solid" onClick={newSession}>
                  New session
                </button>
              </div>
            )}
            {Object.keys(rects)
              .sort()
              .map((id) => {
                const pane = state.panes[id];
                const wideRect = across.panes[id];
                const tallRect = stacked.panes[id];
                if (!pane || !wideRect || !tallRect) return null;
                const own = zoomed === id;
                return (
                  <div key={id} className="pg-slot" data-hidden={Boolean(zoomed) && !own} data-drag={drag?.id === id} style={own ? either(FULL, FULL) : either(wideRect, tallRect)}>
                    <section className="pg-pane" aria-label={pane.name} data-focus={session?.focus === id} onPointerDown={() => (focus(id), see(id))} onFocus={() => focus(id)}>
                      <header
                        onPointerDown={(e) => headDown(e, id)}
                        onPointerMove={headMove}
                        onPointerUp={headUp}
                        onPointerCancel={headUp}
                        onDoubleClick={() => count > 1 && editSession(state.active, (s) => ({ ...s, focus: id, zoom: !s.zoom }))}
                      >
                        <span className="pg-grip">
                          <Icon name="grip" />
                        </span>
                        <Logo kind={pane.kind} />
                        {renaming === id ? (
                          <input
                            autoFocus
                            defaultValue={pane.name}
                            aria-label="Pane name"
                            maxLength={24}
                            onFocus={(e) => e.target.select()}
                            onBlur={(e) => {
                              const name = e.target.value.trim();
                              if (name) editPane(id, (p) => ({ ...p, name }));
                              setRenaming(null);
                            }}
                            onKeyDown={(e) => {
                              if (e.key === 'Escape') e.currentTarget.value = '';
                              if (e.key === 'Enter' || e.key === 'Escape') e.currentTarget.blur();
                            }}
                          />
                        ) : (
                          <strong>{pane.name}</strong>
                        )}
                        <small>{pane.path}</small>
                        {pane.status === 'blocked' ? <em>Needs you</em> : <Mark status={pane.status} />}
                        <span className="pg-tools" onPointerDown={(e) => e.stopPropagation()} onDoubleClick={(e) => e.stopPropagation()}>
                          <button type="button" className="pg-icon" aria-label="Split right" title="Split right" disabled={count >= MAX_PANES} onClick={() => split(id, 'right')}>
                            <Icon name="splitRight" size={14} />
                          </button>
                          <button type="button" className="pg-icon" aria-label="Split down" title="Split down" disabled={count >= MAX_PANES} onClick={() => split(id, 'bottom')}>
                            <Icon name="splitDown" size={14} />
                          </button>
                          {count > 1 && (
                            <button type="button" className="pg-icon" aria-label={own ? 'Unzoom' : 'Zoom'} title={own ? 'Unzoom' : 'Zoom'} onClick={() => editSession(state.active, (s) => ({ ...s, focus: id, zoom: !s.zoom }))}>
                              <Icon name={own ? 'unzoom' : 'zoom'} size={14} />
                            </button>
                          )}
                          <button type="button" className="pg-icon" aria-label="Close pane" title="Close pane" onClick={() => close(id)}>
                            <Icon name="close" size={14} />
                          </button>
                        </span>
                        <button type="button" className="pg-icon" aria-label={`Menu for ${pane.name}`} aria-haspopup="menu" onPointerDown={(e) => e.stopPropagation()} onClick={(e) => openMenu(e.currentTarget, id)}>
                          <Icon name="dots" />
                        </button>
                      </header>
                      <div
                        className="pg-body"
                        onClick={(e) => {
                          if (!window.getSelection()?.toString()) e.currentTarget.querySelector('input')?.focus({ preventScroll: true });
                        }}
                      >
                        {pane.kind === 'agent' ? <Agent pane={pane} answer={(yes) => answer(id, yes)} /> : pane.kind === 'shell' ? <Shell pane={pane} enter={(line) => enter(id, line)} /> : STATIC[pane.kind]}
                      </div>
                    </section>
                  </div>
                );
              })}
            {!zoomed &&
              dividers.map((d, i) => (
                <div
                  key={d.path}
                  className="pg-divider"
                  data-dir={d.dir}
                  role="separator"
                  tabIndex={0}
                  aria-label="Resize panes"
                  aria-orientation={d.dir === 'row' ? 'vertical' : 'horizontal'}
                  aria-valuenow={Math.round(d.ratio * 100)}
                  aria-valuemin={15}
                  aria-valuemax={85}
                  style={either(line(across.dividers[i]!), line(stacked.dividers[i]!))}
                  onPointerDown={(e) => {
                    e.currentTarget.setPointerCapture(e.pointerId);
                    setResizing(true);
                  }}
                  onPointerMove={(e) => pull(e, d)}
                  onLostPointerCapture={() => setResizing(false)}
                  onKeyDown={(e) => nudge(e, d)}
                />
              ))}
            {drop && <div className="pg-drop" style={pct(drop)} />}
          </div>
        </div>
        {drag && (
          <div className="pg-ghost" style={{ transform: `translate(${drag.x + 10}px, ${drag.y + 10}px)` }}>
            <Logo kind={state.panes[drag.id]?.kind ?? 'shell'} />
            {state.panes[drag.id]?.name}
          </div>
        )}
        {popup === 'ports' && ports}
        {popup === 'activity' && <div className="pg-popup pg-activity">{cards}</div>}
        {popup === 'palette' && <Palette commands={commands} close={() => setPopup(null)} />}
        {menu && (
          <div className="pg-menu" role="menu" style={{ left: menu.x, top: menu.y }} onKeyDown={menuKeys}>
            {menu.pane ? (
              <>
                {item('Split right', () => split(menu.pane!, 'right'), count >= MAX_PANES)}
                {item('Split down', () => split(menu.pane!, 'bottom'), count >= MAX_PANES)}
                {item(zoomed ? 'Unzoom pane' : 'Zoom pane', () => editSession(state.active, (s) => ({ ...s, focus: menu.pane!, zoom: !s.zoom })), count < 2)}
                {item('Rename pane', () => setRenaming(menu.pane!))}
                <hr />
                {item('Close pane', () => close(menu.pane!))}
              </>
            ) : (
              <>
                {[...new Set(groups.map((s) => s.machine))].map((machine) => (
                  <div key={machine ?? 'here'} role="group" aria-label={machine ?? 'This computer'}>
                    <h4>
                      <Icon name={machine ? 'server' : 'desktop'} size={14} />
                      {machine ?? 'This computer'}
                    </h4>
                    {groups
                      .filter((s) => s.machine === machine)
                      .map((s) => (
                        <button key={s.session} type="button" role="menuitemradio" aria-checked={s.session === session?.session} onClick={() => show(s.session === session?.session ? state.active : s.id)}>
                          <Deck stacked size={18} programs={programsOf(...tabsOf(s.session))} dot={dotOf(...tabsOf(s.session))} />
                          <span>{s.name}</span>
                          {s.session === session?.session && <Icon name="check" size={14} />}
                        </button>
                      ))}
                  </div>
                ))}
                <hr />
                {item('New session', newSession)}
              </>
            )}
          </div>
        )}
      </div>
      <fieldset>
        <legend className="sr-only">look</legend>
        {LOOKS.map(({ id, label, chrome, ground, ink, accent }) => (
          <label key={id}>
            <input type="radio" name="look" value={id} checked={id === look} onChange={() => pickLook(id)} />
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
      <figcaption>
        {t(lang, 'looks.hint')}
        {changed && (
          <button
            type="button"
            onClick={() => {
              clearTimeout(timer.current);
              setState(START);
              setForwards([]);
              setSide(wide());
              setActivity(false);
              setPopup(null);
              setMenu(null);
            }}
          >
            {t(lang, 'looks.reset')}
          </button>
        )}
      </figcaption>
    </figure>
  );
}
