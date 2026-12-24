# dactyl-bin

_a draft aur package, not published_

## what it is

- built from the client and dactyl-core archives on `get.dactyl.fly`, plus herdr-app from `releases.herdr.dev`
  - `-bin` because the release already builds static dactyl-core with pinned rust and zig, and herdr-app is only used as a binary
- pacman owns `/usr/bin/{dactyl,dactyl-app,dactyl-core}`, `/usr/lib/dactyl`, `/usr/share/dactyl`, the desktop entry, icons and licenses
  - `dcore` is in `/usr/lib/dactyl`, so it is on `PATH` for dactyl only
  - there is no `rex` command
- `dactyl-app` sets up the user's home on first start and again after each package update
- herdr-app's archive carries the Apache-2.0 text as `LICENSE`, with `THIRD-PARTY-NOTICES`; both are installed

## first publish

1. make an account on aur.archlinux.org
2. make a key for it alone: `ssh-keygen -t ed25519 -f ~/.ssh/aur -N ''`, then paste `~/.ssh/aur.pub` into "ssh public key" under my account
3. on github, under settings, secrets and variables, actions:
   - secret `AUR_SSH_KEY`: the content of `~/.ssh/aur`
   - variables `AUR_NAME` and `AUR_EMAIL`: the commit author, public on the aur. without them it is `Dactyl release <release@dactyl.fly>`
4. run the `aur` workflow from the actions tab with "push the package to the aur" on
   - the first push creates `dactyl-bin`

## every release after that

- a release tag runs the `aur` workflow last: it reads the signed checksums, builds, installs and removes the package on arch, then pushes it
- without `AUR_SSH_KEY` it builds, warns and pushes nothing
- a pull request that changes `packaging/aur/` builds the package and never pushes
- `get.dactyl.fly` keeps only the newest release, so the aur package is broken from the deploy until the push, and stays so if the push fails: run the workflow by hand

## by hand

1. `sh packaging/aur/update.sh v<version>`
   - checks the release signature, fills the version and checksums, rewrites `.SRCINFO`
2. in this folder: `makepkg -f`, then `namcap PKGBUILD *.pkg.tar.zst`
3. copy `PKGBUILD .SRCINFO dactyl dactyl-app dactyl.desktop dactyl-bin.install` into a clone of `ssh://aur@aur.archlinux.org/dactyl-bin.git`, commit and push to `master`

- a packaging fix between releases: raise `pkgrel`, run `update.sh` again, merge, then run the workflow by hand

## not checked

- the aarch64 package
- opening a window or starting a server from the package
- a machine with a curl install too: its files in `~/.local/bin` come before `/usr/bin` when that folder is first on `PATH`
