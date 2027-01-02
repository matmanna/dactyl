import { searchIn } from '@/lib/search';

export const GET = searchIn('pt-BR');

export const getConfig = async () => ({
  render: 'static' as const,
});
