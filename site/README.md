# site

_the Dactyl docs, built with waku and fumadocs_

- pages are mdx in `content/docs/`; their order is in `content/docs/meta.json`
- the docs are the home page (`src/lib/shared.ts` sets the docs route to `/`)
- diagrams are hand-drawn svg components in `src/components/diagrams/`, each with a text version
- the mascot is `src/components/mascot.tsx`, redrawn from `assets/app-icon.svg`
- search is static: the index is built to `/api/search` and searched in the browser

## run

- `pnpm install`
- `pnpm dev` serves on http://localhost:3000 (or pass `--port`)
- `pnpm build` writes a static site to `dist/public/`
- `pnpm types:check`
