import { useId } from 'react';
import { PROGRAMS, drawn } from './program-icons';

export type Program = keyof typeof PROGRAMS;
type Box = { x: number; y: number; w: number; h: number; r: number };
type Layer = { program: Program; box: Box; ring: Box; turn: string; plain?: boolean };

// same geometry as clients/linux/shared/dactyl-icons.js: a front tile is 82 x 64
const W = 82;
const H = 64;
const FAN = [
  [0, 0, -5, 1],
  [52, 3, 3, 0.94],
  [94, 5, 8, 0.89],
  [130, 7, 12, 0.85],
] as const;

function fan(programs: Program[]) {
  if (programs.length < 2) {
    const layers = programs.map((program): Layer => ({ program, box: { x: 3.5, y: 3.5, w: W, h: H, r: 18 }, ring: { x: 0, y: 0, w: 89, h: 71, r: 21.5 }, turn: '' }));
    return { layers, view: [0, 0, 89, 71], dot: [80, 8] };
  }
  const xs: number[] = [];
  const ys: number[] = [];
  let dot = [0, 0];
  const layers = programs.slice(0, FAN.length).map((program, i): Layer => {
    const [x, y, deg, s] = FAN[i]!;
    const a = (deg * Math.PI) / 180;
    const turn = (px: number, py: number) => [px * Math.cos(a) - py * Math.sin(a), px * Math.sin(a) + py * Math.cos(a)] as const;
    const [ox, oy] = turn((s - 1) * 41, (s - 1) * 32);
    const cx = x + 41 + ox;
    const cy = y + 32 + oy;
    for (const px of [-44.5, 44.5])
      for (const py of [-35.5, 35.5]) {
        const [rx, ry] = turn(px * s, py * s);
        xs.push(cx + rx);
        ys.push(cy + ry);
      }
    if (i === 0) {
      const [dx, dy] = turn(37, -28);
      dot = [cx + dx, cy + dy];
    }
    return {
      program,
      box: { x: -41, y: -32, w: W, h: H, r: 18 },
      ring: { x: -44.5, y: -35.5, w: 89, h: 71, r: 21.5 },
      turn: `translate(${cx.toFixed(2)} ${cy.toFixed(2)}) rotate(${deg}) scale(${s})`,
    };
  });
  const left = Math.min(...xs);
  const top = Math.min(...ys);
  return { layers, view: [left, top, Math.max(...xs) - left, Math.max(...ys) - top], dot };
}

function pile(programs: Program[]) {
  const layers = programs.slice(0, 3).map((program, d): Layer =>
    d === 0
      ? { program, box: { x: 4, y: 16, w: W, h: H, r: 18 }, ring: { x: 1.5, y: 13.5, w: 87, h: 69, r: 20.5 }, turn: '' }
      : {
          program,
          box: { x: 4 + 5 * d, y: 16 - 8 * d, w: W - 10 * d, h: 30, r: 10 },
          ring: { x: 2 + 5 * d, y: 14 - 8 * d, w: W - 10 * d + 4, h: 34, r: 12 },
          turn: '',
          plain: true,
        },
  );
  return { layers, view: [0, 0, 94, 84], dot: [80, 13] };
}

const rect = ({ x, y, w, h, r }: Box) => ({ x, y, width: w, height: h, rx: r });

// front tile first. size is the height of the front tile in px
export function Deck({ programs, size, stacked = false, bounce = false, dot }: { programs: Program[]; size: number; stacked?: boolean; bounce?: boolean; dot?: string }) {
  const id = useId().replace(/[^\w-]/g, '');
  const { layers, view, dot: at } = stacked ? pile(programs) : fan(programs);
  const [x, y, w, h] = view.map((v) => +v.toFixed(2)) as [number, number, number, number];
  const k = size / H;
  const [cx, cy] = [+at[0]!.toFixed(2), +at[1]!.toFixed(2)];
  const radius = Math.max(14, 8 / k) / 2;
  const notch = radius + Math.max(4, 2 / k);
  return (
    <svg className="pg-deck" data-bounce={bounce && Boolean(dot)} width={+(w * k).toFixed(2)} height={+(h * k).toFixed(2)} viewBox={`${x} ${y} ${w} ${h}`} aria-hidden="true">
      <defs>
        <linearGradient id={`${id}l`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".26" />
          <stop offset=".5" stopColor="#fff" stopOpacity="0" />
          <stop offset="1" stopOpacity=".18" />
        </linearGradient>
        {layers.map((_, i) => (
          <mask key={i} id={`${id}m${i}`} maskUnits="userSpaceOnUse" x={x - 20} y={y - 20} width={w + 40} height={h + 40}>
            <rect x={x - 20} y={y - 20} width={w + 40} height={h + 40} fill="#fff" />
            {layers.slice(0, i).map((l, j) => (
              <rect key={j} {...rect(l.ring)} transform={l.turn || undefined} />
            ))}
            {dot && <circle cx={cx} cy={cy} r={notch} />}
          </mask>
        ))}
      </defs>
      {layers
        .map(({ program, box, turn, plain }, i) => {
          const icon = PROGRAMS[program];
          return (
            <g key={program} mask={`url(#${id}m${i})`}>
              <g transform={turn || undefined}>
                <rect {...rect(box)} fill={icon.bg} />
                {plain ? (
                  <rect {...rect(box)} fill="#000" opacity={0.1 * i} />
                ) : (
                  <>
                    <rect {...rect(box)} fill={`url(#${id}l)`} />
                    <path {...drawn(icon, icon.ink)} transform={`translate(${box.x + (box.w - 37.5) / 2} ${box.y + 13.25}) scale(1.5625)`} />
                  </>
                )}
                <rect {...rect({ x: box.x + 0.75, y: box.y + 0.75, w: box.w - 1.5, h: box.h - 1.5, r: box.r - 0.75 })} fill="none" stroke="#fff" strokeOpacity=".16" strokeWidth="1.5" />
              </g>
            </g>
          );
        })
        .reverse()}
      {dot && <circle cx={cx} cy={cy} r={radius} fill={dot} />}
    </svg>
  );
}
