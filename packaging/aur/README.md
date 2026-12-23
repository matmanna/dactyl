# dactyl-bin

_a draft aur package, not published_

## what it is

- built from a dactyl release's client and dactyl-core archives, plus herdr-app from `releases.herdr.dev`
  - `-bin` because the release already builds static dactyl-core with pinned rust and zig, and herdr-app is only used as a binary
- pacman owns `/usr/bin/{dactyl,dactyl-app,dactyl-core}`, `/usr/lib/dactyl`, `/usr/share/dactyl`, the desktop entry, icons and licenses
  - `dcore` is in `/usr/lib/dactyl`, so it is on `PATH` for dactyl only
  - there is no `rex` command
- `dactyl-app` sets up the user's home on first start and again after each package update
- herdr-app's archive carries the Apache-2.0 text as `LICENSE`, with `THIRD-PARTY-NOTICES`; both are installed

## before publishing

- make the github repo public, or the release downloads fail
- tag a release from a commit that has `packaging/aur/`
- check on the aur that `dactyl-bin` is free and what else provides `dactyl`

## publish a release

1. `gh release download v<version> -p 'SHA256SUMS*' -D /tmp/sums`
2. `sh packaging/aur/update.sh v<version> /tmp/sums`
   - checks the release signature, fills the version and checksums, rewrites `.SRCINFO`
3. in this folder: `makepkg -f`, then `namcap PKGBUILD *.pkg.tar.zst`
4. copy `PKGBUILD .SRCINFO dactyl dactyl-app dactyl.desktop dactyl-bin.install` into the aur repo, commit and push

- after editing `dactyl`, `dactyl-app` or `dactyl.desktop`, update their sums in `PKGBUILD` (`sha256sum`) and raise `pkgrel`

## not checked

- the aarch64 package
- opening a window or starting a server from the package
- an install with pacman, and `namcap`
- a machine with a curl install too: its files in `~/.local/bin` come before `/usr/bin` when that folder is first on `PATH`
