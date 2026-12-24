# packaging

_where dactyl can be installed from, and what each place needs_

| place | state | what it needs |
| --- | --- | --- |
| `curl -fsSL https://get.dactyl.fly \| sh` | live | nothing, a release tag updates it |
| deb and rpm | made by a release tag | the secret `RELEASE_GPG_KEY`: see below |
| nix flake | made by a release tag | nothing |
| aur, `dactyl-bin` | built and tested, not published | an aur account (sign-ups are closed) and one secret: see [aur](aur/README.md) |
| winget | not started | one real run of `install.ps1` on windows, and a release that stays at its address |
| homebrew, own tap | not started | a window app for macos. without it a tap has only `dactyl-core` |

## deb and rpm

- [linux/build.sh](linux/build.sh) makes them from the release files, and the apt and dnf repositories around them
- without `RELEASE_GPG_KEY` a release has the packages and no repositories, so the apt and dnf commands in the docs do not work
- make the key once, for this alone:
  1. `export GNUPGHOME=$(mktemp -d)`
  2. `gpg --batch --passphrase '' --quick-gen-key 'Dactyl release <release@dactyl.fly>' rsa4096 sign never`
  3. `gpg --armor --export-secret-keys > dactyl-release-gpg.asc`, and keep that file somewhere private and backed up
  4. `gh secret set RELEASE_GPG_KEY < dactyl-release-gpg.asc`
- a new key breaks updates for everyone who installed with the old one, until they fetch `dactyl.sources` or `dactyl.repo` again

## nix

- [nix/pack.sh](nix/pack.sh) makes `nix.tar.gz`, a flake that names the files and checksums of one release
- a flake lock on an older release stops building when the next one is out
- not tried: nixos itself, and a real graphics card

## not planned

- homebrew core: takes stable versions only, and wants 225 stars (or 90 forks or watchers) when you submit your own project
- flathub: does not take ai-assisted manifests, and refuses most terminals and apps that depend on the host
- crates.io, npm and pypi: `dactyl` is taken on all of them, and none can install the window

## before more than the aur

- make the github repo public
  - release files then have a permanent address: `get.dactyl.fly` keeps only the newest release
  - winget and homebrew both check that old versions still download
- each new place gets its own workflow called from `release.yml` after `dist`, like `aur.yml`: build and install in a clean container first, publish second, and only warn when its secret is missing
