# site

_the Dactyl docs, built with waku and fumadocs_

- pages are mdx in `content/docs/`; their order is in `content/docs/meta.json`
- the docs are the home page (`src/lib/shared.ts` sets the docs route to `/`)
- diagrams are hand-drawn svg components in `src/components/diagrams/`, each with a text version
- the mascot is `src/components/mascot.tsx`, redrawn from `brand/app-icon.svg`
- search is static: the index is built to `/api/search` and searched in the browser

## analytics

- page views, page leaves, presses of the install copy button, and showing and answering the two star prompts go to posthog
- the answers to the star prompts stay in the browser's own storage, see `src/components/star-prompts.tsx`
- no cookies or stored ids, no session recording, no click tracking; off on localhost and for browsers that send do not track or global privacy control
- set `WAKU_PUBLIC_POSTHOG_KEY` (project api key) at build time to turn it on; without it posthog never loads
- `WAKU_PUBLIC_POSTHOG_HOST` is optional: `https://us.i.posthog.com` by default, `https://eu.i.posthog.com` for eu projects
- code: `src/lib/analytics.ts`

## run

- `pnpm install`
- `pnpm dev` serves on http://localhost:3000 (or pass `--port`)
- `pnpm build` writes a static site to `dist/public/`
- `pnpm types:check`
