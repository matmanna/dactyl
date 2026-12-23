import { Fragment } from 'react';

const names: Record<string, string> = { pageup: 'Page Up', pagedown: 'Page Down' };

function label(key: string, chord: boolean) {
  if (key.length === 1) return chord ? key.toUpperCase() : key;
  return names[key] ?? key.charAt(0).toUpperCase() + key.slice(1);
}

export function Keys({ children }: { children: string }) {
  let rest = children;
  const mods: string[] = [];
  for (let m; (m = /^(ctrl|shift|alt|cmd)[-+](?=.)/.exec(rest)); rest = rest.slice(m[0].length)) mods.push(m[1]!);
  const choices = rest.length > 1 ? rest.split('/') : [rest];
  const chord = mods.length > 0;
  return (
    <kbd className="dx-keys not-prose">
      {mods.map((mod) => (
        <kbd key={mod}>{label(mod, chord)}</kbd>
      ))}
      {choices.map((key, i) => (
        <Fragment key={key}>
          {i > 0 && '/'}
          <kbd>{label(key, chord)}</kbd>
        </Fragment>
      ))}
    </kbd>
  );
}
