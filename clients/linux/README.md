# dactyl linux client

Linux desktop deliverable as a fork-ready distribution of `herdr-app`:

- `layout/` — `layouts/dactyl.json`, the Dactyl window layout
- `theme/` — `themes/dactyl.json` from the Paper live tokens (`DESIGN.md`)
- `mods/` — `dactyl-studio-sidebar`, `dactyl-activity`, `dactyl-device-switcher`, `dactyl-status`
- `setup/` — first-run setup script: installs layout/theme/mods into `~/.config/herdr-app`, writes defaults (`restore_screen = true`, telemetry off), enables the core user service, installs the `dactyl` launcher and desktop entry
- `assets/` — icons for the client

Build/run notes live here once phase 0 completes.

## Run Dactyl separately (never touches your real Herdr)

```sh
clients/linux/setup/run-dactyl.sh      # starts an isolated window in ~/.herdr-app-dactyl
```

The desktop entry `clients/linux/setup/dactyl.desktop` (installed to
`~/.local/share/applications/dactyl.desktop`) launches that same command, so
Dactyl appears in your app launcher. It is a separate herdr-app home/socket and
runs alongside the real Herdr window; both still share herdr-core terminals.

`clients/linux/setup/install.sh` is safe by default (isolated home). Pass
`--apply` only if you really want to install into `~/.config/herdr-app`.
