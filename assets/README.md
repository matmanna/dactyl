# dactyl assets

provenance for design assets exported from the Dactyl Paper file.

- paper file: `01MA2YBP7AAYSGJ4DGASZQHSNN` ("Dactyl", page `Pa1`)
- exported: 2026-12-18 (UTC)
- source of truth for colors, type and screens: `DESIGN.md` and the Paper file

## reference/

PNG exports of the artboards at 1x, used for visual diffing while building:

- `desktop-workspace.png` (`aBE`)
- `desktop-workspace-glass.png` (`a30R`) — glass is post-v1
- `desktop-command-palette.png` (`a2GE`)
- `desktop-device-switcher.png` (`aHP`) — stale per `research/06-design.md`
- `desktop-sidebar-activity.png` (`aLW`) — stale per `research/06-design.md`
- `desktop-settings.png` (`a2GB`)
- `phone-activity.png` (`aEO`)
- `phone-studio.png` (`a2GD`)
- `phone-terminal.png` (`a2GC`)
- `style-guide.png` (`aT2`)
- `logo-silhouettes.png` (`a18L`)
- `logo-shading.png` (`a1J3`)

## logo-candidates/

SVG exports of logo and app-icon explorations. These are candidates, not final
shipping marks; the final variant is an open decision (D6).

**Chosen for v1 (owner decision, 2026-12-18): "Both wings, simple gradient"**
- `../app-icon.svg` — v1 app icon, copied from `both-wings-simple.svg` (paper node `a2VS`)

Other candidates:
- `app-icon-240.svg` — Style guide app icon (`a178`)
- `dawn.svg`, `lagoon.svg`, `ember.svg` — D3 shaded gradient options
- `dawn-mouth.svg` — Dawn with dark mouth
- `soft-recess.svg`, `light-recess.svg` — mouth shadow variants
- `near-wing-simple.svg`, `both-wings-simple.svg` — simple Dawn gradient
- `near-wing-full.svg`, `both-wings-full.svg` — full Dawn gradient

Before release: produce Linux hicolor sizes (16/32/48/64/96/128/256/512),
Android adaptive foreground/background + monochrome + notification mark, and
flat one-color variants, each with provenance recorded here.
