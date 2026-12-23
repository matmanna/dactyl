import type { PostHog } from 'posthog-js';

const key = import.meta.env.WAKU_PUBLIC_POSTHOG_KEY as string | undefined;
const host = (import.meta.env.WAKU_PUBLIC_POSTHOG_HOST as string | undefined) || 'https://us.i.posthog.com';

let client: Promise<PostHog | null> | undefined;

// off without a key, on localhost, and for browsers that ask not to be tracked
export function start() {
  if (client || !key || /^(localhost|127\.|\[::1\])/.test(location.hostname)) return;
  if (navigator.doNotTrack === '1' || (navigator as { globalPrivacyControl?: boolean }).globalPrivacyControl) return;
  client = import('posthog-js')
    .then(({ default: posthog }) => {
      posthog.init(key, {
        api_host: host,
        persistence: 'memory',
        person_profiles: 'never',
        capture_pageview: 'history_change',
        capture_pageleave: true,
        autocapture: false,
        capture_heatmaps: false,
        capture_dead_clicks: false,
        capture_exceptions: false,
        capture_performance: false,
        disable_session_recording: true,
        disable_surveys: true,
        advanced_disable_flags: true,
        disable_external_dependency_loading: true,
      });
      return posthog;
    })
    .catch(() => null);
}

export function track(event: string, properties?: Record<string, string>) {
  void client?.then((posthog) => posthog?.capture(event, properties));
}
