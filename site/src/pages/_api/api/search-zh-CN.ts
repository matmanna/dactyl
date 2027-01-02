import { searchIn } from '@/lib/search';

export const GET = searchIn('zh-CN');

export const getConfig = async () => ({
  render: 'static' as const,
});
