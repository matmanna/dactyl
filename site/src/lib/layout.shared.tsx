import type { BaseLayoutProps } from 'fumadocs-ui/layouts/shared';
import { appName } from './shared';

export function baseOptions(): BaseLayoutProps {
  return {
    nav: {
      title: (
        <span className="dx-brand">
          <img src="/icon.svg" alt="" width={22} height={22} />
          <span>{appName}</span>
        </span>
      ),
      url: '/',
    },
  };
}
