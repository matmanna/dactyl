'use client';
import { useRouter } from 'waku/router/client';
import { langOf } from './i18n';

export const useLang = () => langOf(useRouter().path);
