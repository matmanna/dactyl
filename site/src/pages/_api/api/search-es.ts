import { searchIn } from '@/lib/search';

export const GET = searchIn('es');

export const getConfig = async () => ({
  render: 'static' as const,
});
