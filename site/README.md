# site

_the Dactyl docs, built with waku and fumadocs_

- pages are mdx in `content/docs/`; their order is in `content/docs/meta.json`
- the docs are the home page (`src/lib/shared.ts` sets the docs route to `/`)
- diagrams are hand-drawn svg components in `src/components/diagrams/`, each with a text version
- the mascot is `src/components/mascot.tsx`, redrawn from `brand/app-icon.svg`
- search is static: the index is built to `/api/search` and searched in the browser

## translations

- languages and translated files are listed in `i18n/config.json`: the README, the home page, getting started and the site's own strings in `i18n/ui.json`
- other pages show the English text. `/start` stays English, `/zh-CN/start` is the translation
- `i18n/record/<language>.json` has a hash of the English block each translated block was made from. blank lines part the blocks
- `node tools/i18n/changed.mjs [language]` prints the changed, new and removed blocks as json
- fill in each `translation` and run `node tools/i18n/apply.mjs filled.json` (`-` reads stdin). it keeps the other blocks byte for byte, and writes nothing if a command, link, number, component or anchor does not match
- after editing a translation file by hand to match the English, run `node tools/i18n/apply.mjs --adopt <language> [file]`
- `node tools/i18n/check.mjs`, part of `tools/check.sh site`, lists outdated translations and fails on a bad or unrecorded one
- `i18n/glossary.json` has the names that stay as they are and the terms each language uses

## what's new

- `content/docs/whats-new.mdx` is made from the notes of the app, `clients/linux/mods/dactyl-whats-new/releases/<version>/`, by `node site/tools/whats-new.mjs`. change the notes, not the page
- it runs at each release, after `releases/next` became the version's folder. commit what it changes
  - the clips and stills are copied to `public/img/whats-new/<version>/`, because a deploy sends only this folder. a copy stays when the app drops its own
  - dates come from the github releases. a version that is not out yet gets today's, and the next run corrects it
  - `releases/next` is left out
- `tools/whats-new.json` has the dates, pictures for versions whose notes have none, and the versions before 0.1.0-beta.12, which have no notes in the app
- `tools/check.sh site` runs it with `--check`, which fails when the page or a picture is out of date

## analytics

- these events go to posthog, and no others:
  - page views and page leaves
  - presses of the install copy button, with the tab that was picked
  - the star note and the copy card: shown, dismissed
  - presses of a star link (the note, the card, the bubble on a phone or the sidebar's github icon) and of the card's help links (x or issue)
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
