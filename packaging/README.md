# packaging

_where dactyl can be installed from, and what each place needs_

| place | state | what it needs |
| --- | --- | --- |
| `curl -fsSL https://get.dactyl.fly \| sh` | live | nothing, a release tag updates it |
| aur, `dactyl-bin` | ready to publish | an aur account and one secret: see [aur](aur/README.md) |
| deb and rpm | not started | a signed apt and dnf repo on `get.dactyl.fly`, and `dactyl update` refusing a copy that apt or dnf owns |
| winget | not started | one real run of `install.ps1` on windows, and a release that stays at its address |
| homebrew, own tap | not started | a window app for macos. without it a tap has only `dactyl-core` |

## not planned

- homebrew core: takes stable versions only, and wants 225 stars (or 90 forks or watchers) when you submit your own project
- flathub: does not take ai-assisted manifests, and refuses most terminals and apps that depend on the host
- crates.io, npm and pypi: `dactyl` is taken on all of them, and none can install the window

## before more than the aur

- make the github repo public
  - release files then have a permanent address: `get.dactyl.fly` keeps only the newest release
  - winget and homebrew both check that old versions still download
- each new place gets its own workflow called from `release.yml` after `dist`, like `aur.yml`: build and install in a clean container first, publish second, and only warn when its secret is missing
