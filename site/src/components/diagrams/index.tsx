import { Edge, Figure, Label, Node } from './parts';

export { Key } from './parts';

export function ArchitectureDiagram() {
  const f = 'arch';
  return (
    <Figure
      id={f}
      width={760}
      height={460}
      title="how dactyl fits together"
      desc="the dactyl window talks to dactyl-core, which keeps terminals alive in holder processes; a phone client and remote machines are planned."
      text={
        <ul>
          <li>the dactyl window is herdr-app with its own app home holding the dactyl layout, themes and mods</li>
          <li>it starts dactyl-core through a small shim named hc, and talks to it over stdin and stdout</li>
          <li>dactyl-core keeps every terminal in a holder process, so programs outlive the window and a core restart</li>
          <li>programs in a terminal report status (OSC 7501) and how to resume (OSC 7577) back to the core</li>
          <li>planned, not built: a phone client over the core's encrypted network module, and remote machines running their own dactyl-core over ssh</li>
        </ul>
      }
    >
      <Node x={20} y={20} w={310} h={86} kind="ours" title="dactyl window" sub={['herdr-app in its own app home', 'dactyl layout, themes, mods']} />
      <Node x={540} y={20} w={200} h={86} kind="later" title="phone" sub={['android first', 'not started']} />
      <Node x={210} y={190} w={330} h={100} kind="ours" title="dactyl-core" sub={['fork of herdr-core', 'holders own terminals', 'resume rules, OSC 7577, OSC 7501']} />
      <Node x={590} y={200} w={150} h={80} kind="later" title="remote machine" sub={['its own dactyl-core', 'over ssh']} />
      <Node x={60} y={370} w={180} h={64} title="shell" sub={['kept terminal']} />
      <Node x={290} y={370} w={180} h={64} title="claude code" sub={['reports via hook']} />
      <Node x={520} y={370} w={180} h={64} title="npm run dev" sub={['relaunch rule']} />

      <Edge fig={f} d="M175 106 C175 150 300 150 320 188" both />
      <Label x={196} y={132} anchor="start" sub>
        stdin and stdout, through the hc shim
      </Label>
      <Edge fig={f} d="M640 106 C640 150 520 150 500 188" dash />
      <Label x={600} y={134} anchor="end" sub>
        planned: encrypted network module
      </Label>
      <Edge fig={f} d="M540 240 L588 240" dash both />
      <Label x={564} y={232} sub>
        ssh
      </Label>
      <Edge fig={f} d="M300 290 C300 330 150 330 150 368" both />
      <Edge fig={f} d="M375 290 L380 368" both />
      <Edge fig={f} d="M450 290 C450 330 610 330 610 368" both />
      <Label x={380} y={456} sub>
        holders keep each terminal; programs send status and resume reports back up
      </Label>
    </Figure>
  );
}

type Cell = { t: string; s: 'kept' | 'restart' | 'gone' | 'back' };
const SURVIVE: { layer: string; cells: Cell[] }[] = [
  {
    layer: 'window',
    cells: [
      { t: 'closed', s: 'gone' },
      { t: 'not checked', s: 'restart' },
      { t: 'closed', s: 'gone' },
    ],
  },
  {
    layer: 'dactyl-core',
    cells: [
      { t: 'keeps running', s: 'kept' },
      { t: 'restarts', s: 'restart' },
      { t: 'starts again', s: 'restart' },
    ],
  },
  {
    layer: 'programs',
    cells: [
      { t: 'keep running', s: 'kept' },
      { t: 'keep running', s: 'kept' },
      { t: 'relaunched or a shell', s: 'back' },
    ],
  },
  {
    layer: 'layout, folders',
    cells: [
      { t: 'kept', s: 'kept' },
      { t: 'kept', s: 'kept' },
      { t: 'read back from disk', s: 'back' },
    ],
  },
  {
    layer: 'old screen',
    cells: [
      { t: 'still live', s: 'kept' },
      { t: 'still live', s: 'kept' },
      { t: 'only if restore_screen', s: 'gone' },
    ],
  },
];
const FILL = { kept: 'var(--dx-yes)', back: 'var(--color-fd-primary)', restart: 'var(--dx-partial)', gone: 'var(--dx-later)' };

export function SurvivalDiagram() {
  const f = 'survive';
  const cols = ['close the window', 'core restart or update', 'reboot'];
  const x0 = 170;
  const cw = 190;
  const rh = 52;
  return (
    <Figure
      id={f}
      width={760}
      height={60 + SURVIVE.length * rh + 40}
      title="what survives closing the window, a core restart and a reboot"
      desc="closing the window and restarting the core leave programs running; a reboot ends them, then reported and rule-matched programs relaunch and the rest get a shell."
      text={
        <ul>
          <li>close the window: dactyl-core and every program keep running; reopening shows them again</li>
          <li>restart or update the core: holder processes keep the terminals and programs running while the core restarts</li>
          <li>reboot: programs end. kept terminals come back in their saved folders. a program that reported a resume command (OSC 7577), or whose command fits a relaunch rule, is started again. anything else gets a shell</li>
          <li>the old screen after a reboot is shown only when restore_screen = true is set; it is off by default</li>
          <li>what the window does during a core restart was not checked for this page</li>
        </ul>
      }
    >
      {cols.map((c, i) => (
        <Label key={c} x={x0 + i * cw + cw / 2} y={30}>
          {c}
        </Label>
      ))}
      {SURVIVE.map((row, r) => (
        <g key={row.layer}>
          <Label x={20} y={50 + r * rh + 26} anchor="start">
            {row.layer}
          </Label>
          {row.cells.map((c, i) => (
            <g key={i}>
              <rect
                x={x0 + i * cw + 6}
                y={50 + r * rh}
                width={cw - 12}
                height={rh - 10}
                rx={8}
                fill={FILL[c.s]}
                fillOpacity={0.14}
                stroke={FILL[c.s]}
                strokeOpacity={0.55}
              />
              <Label x={x0 + i * cw + cw / 2} y={50 + r * rh + 26}>
                {c.t}
              </Label>
            </g>
          ))}
        </g>
      ))}
      <g transform={`translate(20 ${60 + SURVIVE.length * rh + 14})`}>
        {(
          [
            ['kept', 'kept running'],
            ['back', 'comes back'],
            ['restart', 'restarts'],
            ['gone', 'gone or off by default'],
          ] as const
        ).map(([k, t], i) => (
          <g key={k} transform={`translate(${i * 175} 0)`}>
            <rect width={14} height={10} rx={3} y={-9} fill={FILL[k]} fillOpacity={0.4} stroke={FILL[k]} />
            <Label x={20} y={0} anchor="start" sub>
              {t}
            </Label>
          </g>
        ))}
      </g>
    </Figure>
  );
}

const SETUPS: { name: string; app: string; appSub: string; appKind: 'ours' | 'theirs' | 'later'; core: string; coreKind: 'ours' | 'theirs' | 'later' }[] = [
  { name: 'herdr', app: 'herdr-app', appSub: 'stock layouts', appKind: 'theirs', core: 'herdr-core', coreKind: 'theirs' },
  { name: 'dactyl layout on herdr', app: 'herdr-app', appSub: '+ dactyl layout, themes, mods', appKind: 'ours', core: 'herdr-core', coreKind: 'theirs' },
  { name: 'dactyl-core drop-in', app: 'herdr-app', appSub: '+ core switch mod', appKind: 'ours', core: 'dactyl-core', coreKind: 'ours' },
  { name: 'dactyl, recommended', app: 'separate app home', appSub: 'layout, themes, mods', appKind: 'ours', core: 'dactyl-core', coreKind: 'ours' },
  { name: 'full forks', app: 'forked app', appSub: 'not started', appKind: 'later', core: 'dactyl-core', coreKind: 'ours' },
];

export function SetupsDiagram() {
  const f = 'setups';
  const rh = 70;
  return (
    <Figure
      id={f}
      width={760}
      height={SETUPS.length * rh + 20}
      title="which app talks to which server in each setup"
      desc="five setups, each an app connected to a server: herdr-core for the first two, dactyl-core for the rest."
      text={
        <ul>
          {SETUPS.map((s) => (
            <li key={s.name}>
              {s.name}: {s.app} ({s.appSub}) on {s.core}
            </li>
          ))}
        </ul>
      }
    >
      {SETUPS.map((s, i) => {
        const y = 10 + i * rh;
        return (
          <g key={s.name}>
            <Label x={20} y={y + 31} anchor="start">
              {s.name}
            </Label>
            <Node x={230} y={y} w={250} h={54} kind={s.appKind} title={s.app} sub={[s.appSub]} />
            <Edge fig={f} d={`M480 ${y + 27} L560 ${y + 27}`} />
            <Node x={562} y={y + 5} w={178} h={44} kind={s.coreKind} title={s.core} />
          </g>
        );
      })}
    </Figure>
  );
}

export function ResumeDiagram() {
  const f = 'resume';
  const box = (y: number, t: string, sub?: string) => <Node x={40} y={y} w={330} h={sub ? 56 : 44} title={t} sub={sub ? [sub] : undefined} />;
  return (
    <Figure
      id={f}
      width={760}
      height={420}
      title="what dactyl-core does when a kept terminal's program is lost"
      desc="a never or deny rule wins, then a reported resume command, then a relaunch rule; anything else gets a shell in the saved folder."
      text={
        <ol>
          <li>a kept terminal's program is lost, for example after a reboot</li>
          <li>if the first rule that fits the command says never or deny: a shell in the saved folder</li>
          <li>else, if the program reported a resume command over OSC 7577: that command runs</li>
          <li>else, if the command seen while it ran fits a relaunch rule: that command runs again</li>
          <li>else: a shell in the saved folder</li>
          <li>guards for every relaunch: lost again within 10 seconds means a shell; a command line that looks like it carries a secret is never stored</li>
        </ol>
      }
    >
      {box(10, 'kept terminal lost', 'reboot, crash, holder gone')}
      {box(110, 'first fitting rule says never or deny?')}
      {box(210, 'program reported OSC 7577?')}
      {box(310, 'seen command fits a relaunch rule?')}
      <Node x={470} y={110} w={250} h={44} title="shell in saved folder" />
      <Node x={470} y={210} w={250} h={44} kind="ours" title="run the reported command" />
      <Node x={470} y={310} w={250} h={44} kind="ours" title="run the command again" />
      <Node x={470} y={370} w={250} h={40} title="shell in saved folder" />
      <Edge fig={f} d="M205 66 L205 108" />
      <Edge fig={f} d="M205 154 L205 208" />
      <Edge fig={f} d="M205 254 L205 308" />
      <Edge fig={f} d="M370 132 L468 132" />
      <Edge fig={f} d="M370 232 L468 232" />
      <Edge fig={f} d="M370 332 L468 332" />
      <Edge fig={f} d="M205 354 C205 392 300 390 468 390" />
      <Label x={418} y={124} sub>yes</Label>
      <Label x={418} y={224} sub>yes</Label>
      <Label x={418} y={324} sub>yes</Label>
      <Label x={220} y={186} anchor="start" sub>no</Label>
      <Label x={220} y={286} anchor="start" sub>no</Label>
      <Label x={300} y={384} anchor="start" sub>no</Label>
    </Figure>
  );
}
