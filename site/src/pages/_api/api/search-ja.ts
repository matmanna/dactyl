import { searchIn } from '@/lib/search';

export const GET = searchIn('ja');

export const getConfig = async () => ({
  render: 'static' as const,
});
