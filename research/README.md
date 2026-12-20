# dactyl research

_notes behind the design and technical decisions for dactyl, a terminal for coding agents_

written 2026-12-17. each file says where its claims come from. anything marked "not verified" is a guess or an inference.

## files

- [01-rex.md](01-rex.md): how rex works, what it does well, what its ui looks like
- [02-herdr.md](02-herdr.md): how herdr works, what it does well, where it falls short
- [03-rex-vs-herdr.md](03-rex-vs-herdr.md): startup and resume compared, and the decision on what to build on
- [04-architecture.md](04-architecture.md): server, protocol, performance targets, security choices
- [05-platforms.md](05-platforms.md): native shells on macos, ios and linux, and how theming works on each
- [06-design.md](06-design.md): design decisions, screens drawn so far, logo, naming
- [07-features.md](07-features.md): planned features and their state
- [08-open-questions.md](08-open-questions.md): decisions still open, spikes to run, things not verified
- [09-superlogical-vision.md](09-superlogical-vision.md): what rex's makers say they are building, and what it changes for dactyl
- [10-stacks-and-commands.md](10-stacks-and-commands.md): herdr-app's stack layout node (json shape, active, header, layout.select) and the full 81-command list by domain

## where the design lives

- paper file "Dactyl": https://app.paper.design/file/01MA2YBP7AAYSGJ4DGASZQHSNN
- product notes: `PRODUCT.md`
- workspace brief: `.impeccable/surfaces/workspace.md` (its direction section is out of date, see 08)

## newer than these notes

- [../plan/](../plan/README.md) was written after reading the herdr-core and herdr-app source. where it disagrees with 02, 03, 04 or 05 here, the plan is right.
- the main changes: herdr-core already has rex's resume and status protocols; herdr-app is gpui with javascript mods, which conflicts with the native shells in 05.

## status in one place

- base: build on `herdr-core`, recommended, gated on a two-day spike (03)
- clients: swiftui on macos and ios, gtk4 with libadwaita on linux (05)
- desktop screens drawn: workspace, device switcher, activity sidebar, command palette, settings (resume page)
- phone screens drawn: activity, studio, terminal
- logo: silhouette chosen (baby proportions, head on a neck, near wing shoulder, thin far wing); shading and gradient still in progress (06)
- name: dactyl, with `dax` as a possible short command (06)
