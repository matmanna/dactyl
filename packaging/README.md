# packaging

_where dactyl can be installed from, and what each place needs_

| place | state | what it needs |
| --- | --- | --- |
| `curl -fsSL https://get.dactyl.fly \| sh`, and `install.ps1` for windows | live | nothing, a release tag updates it |
| deb and rpm | made by a release tag | the secret `RELEASE_GPG_KEY`: see below |
| nix flake, `github:matmanna/dactyl` | updated by a release tag | a public github repo |
| aur, `dactyl-bin` | built and tested, not published | an aur account (sign-ups are closed) and one secret: see [aur](aur/README.md) |
| winget | not started | one real run of `install.ps1` on windows, and a release that stays at its address |
| homebrew, own tap | not started | a formula or cask, and a release that stays at its address |

## deb and rpm

- [linux/build.sh](linux/build.sh) makes them from the release files, and the apt and dnf repositories around them. [linux/sign.sh](linux/sign.sh) signs both, in a job of its own on a release tag
- a release tag stops without `RELEASE_GPG_KEY`: a deploy replaces every file, so it would take the repositories away
- make the key once, for this alone:
  1. `export GNUPGHOME=$(mktemp -d)`
  2. `gpg --batch --passphrase '' --quick-gen-key 'Dactyl release <release@dactyl.fly>' rsa4096 sign never`
  3. `gpg --armor --export-secret-keys > dactyl-release-gpg.asc`, and keep that file somewhere private and backed up
  4. `gh secret set RELEASE_GPG_KEY < dactyl-release-gpg.asc`
- a new key breaks updates for everyone who installed with the old one, until they fetch `dactyl.sources` or `dactyl.repo` again

## nix

- `flake.nix` is at the top of the repo, the package in [nix/package.nix](nix/package.nix)
- it installs the built files of the release named in `nix/release.json`, not the source around it
- `nix build .#dactyl-core` builds dactyl-core from `core/` instead. a new ghostty commit in `core/scripts/fetch-ghostty.sh` needs its hash, and any changed zig packages, in [nix/dactyl-core.nix](nix/dactyl-core.nix)
- the label `nix` on a pull request runs `.github/workflows/nix-vm.yml`: that build, then a nixos machine with the module on, once per core
- a release tag runs `nix/update.sh`, builds the result and commits `release.json` to `main`. by hand: `sh packaging/nix/update.sh v<version>`
- the commit a tag points at still names the release before it, so use `main`, not a tag
- tried in a nixos virtual machine on x86_64, with software rendering. not tried: a real graphics card, and arm

## not planned

- homebrew core: takes stable versions only, and wants 225 stars (or 90 forks or watchers) when you submit your own project
- flathub: does not take ai-assisted manifests, and refuses most terminals and apps that depend on the host
- crates.io, npm and pypi: `dactyl` is taken on all of them, and none can install the window

## adding another

- `get.dactyl.fly` keeps only the newest release. winget and homebrew need old versions too: use the files of the github release
- each new place gets its own workflow called from `release.yml` after `publish`, like `aur.yml`: build and install in a clean container first, publish second, and only warn when its secret is missing
