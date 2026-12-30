import { Edge, Figure, Label, Node } from './parts';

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
