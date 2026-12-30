# site

_the Dactyl docs, built with waku and fumadocs_

- pages are mdx in `content/docs/`; their order is in `content/docs/meta.json`
- the docs are the home page (`src/lib/shared.ts` sets the docs route to `/`)
- diagrams are hand-drawn svg components in `src/components/diagrams/`, each with a text version
- the mascot is `src/components/mascot.tsx`, redrawn from `brand/app-icon.svg`
- search is static: the index is built to `/api/search` and searched in the browser

## analytics

- these events go to posthog, and no others:
  - page views and page leaves
  - presses of the install copy button, with the tab that was picked
  - the star note and the copy card: shown, dismissed
  - presses of a star link (the note, the card or the sidebar's github icon) and of the card's help links (x or issue)
- posthog adds its usual properties to each event: page address, referrer, browser, system, language, time zone and screen size. page views and page leaves also carry how far the last page was scrolled
- no other clicks are collected: autocapture, heatmaps and dead clicks are off, and so is session recording
- posthog sets no cookies and stores nothing in the browser; its visitor and session ids are random, kept in memory and gone when the page is closed or reloaded
- the star prompts keep their own state (when the visit started, its first page, what was shown or answered) in the browser's local and session storage; that state is not sent
- off on localhost and for browsers that send do not track or global privacy control
- set `WAKU_PUBLIC_POSTHOG_KEY` (project api key) at build time to turn it on; without it posthog never loads
- `WAKU_PUBLIC_POSTHOG_HOST` is optional: `https://us.i.posthog.com` by default, `https://eu.i.posthog.com` for eu projects
- code: `src/lib/analytics.ts`

## run

- `pnpm install`
- `pnpm dev` serves on http://localhost:3000 (or pass `--port`)
- `pnpm build` writes a static site to `dist/public/`
- `pnpm types:check`
