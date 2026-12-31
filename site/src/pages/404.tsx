import { Link } from 'waku';
import { Mascot } from '@/components/mascot';

export default function NotFound() {
  return (
    <main className="dx-404">
      <Mascot size={96} label="Dactyl looking a little lost" />
      <h1>page not found</h1>
      <p>there is no page at this address.</p>
      <Link to="/">go to the home page</Link>
    </main>
  );
}

export async function getConfig() {
  return { render: 'static' } as const;
}
