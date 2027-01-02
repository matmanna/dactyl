import { searchIn } from '@/lib/search';

export const GET = searchIn('en');

export const getConfig = async () => ({
  render: 'static' as const,
});
