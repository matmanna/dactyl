# install

_the one-line installer, its release files, and a count of how often it is fetched_

a cloudflare worker at `get.dactyl.fly`. it serves `install.sh`, serves the release files beside it, and adds one to a counter each time `curl` or `wget` fetches the script.

```sh
curl -fsSL https://get.dactyl.fly | sh
```

## what it does

- `GET /` (also `/install.sh` and `/install`): the script
  - counted only when the user agent starts with `curl/` or `wget/`
  - two numbers are kept in workers kv: `total` and `day:<yyyy-mm-dd>`
  - nothing about the caller is stored: no address, no user agent
- `GET /count`: `{"total": n, "today": n}`
- `GET /releases/...`: the files in `dist/releases/`, served as static assets

## what install.sh does

1. runs `/releases/core/install.sh`, the dactyl-core installer from `core/distribution/`
2. reads `/releases/app/beta.json` (`{version, url, sha256}`), downloads the window app, checks the sha256, unpacks it to `~/.local/share/dactyl/app`
   - the window app is herdr-app (Apache-2.0), shipped with its `LICENSE` and `THIRD-PARTY-NOTICES`
   - it is used from that folder only: a herdr-app already on the machine is not replaced
3. does the same for `/releases/client/beta.json`, into `~/.local/share/dactyl/client`
4. runs `clients/linux/setup/install.sh --no-switch` from there, which fills `~/.herdr-app-dactyl`
5. writes `~/.local/bin/dactyl-app`, which starts the window, and `dactyl.desktop` when there is none

- `DACTYL_RELEASES_URL` picks another release host
- `DACTYL_CHANNEL=stable` reads `client/stable.json`

## publish a release

- `VERSION` at the repo root holds the dactyl version; `core/crates/dactyl-core/Cargo.toml` holds dactyl-core's
- `app.lock` pins the window app: version, url and sha256
- by tag: `git tag v$(cat VERSION) && git push origin v$(cat VERSION)`
  - `.github/workflows/release.yml` builds dactyl-core as a static musl binary, runs `build-dist.sh`, deploys this worker and creates a GitHub release
  - a tag with a `-` in it becomes a prerelease
  - it needs the `CLOUDFLARE_API_TOKEN` secret and the `CLOUDFLARE_ACCOUNT_ID` variable
  - a manual run of the workflow builds the files and publishes nothing
- by hand
  - `sh core/scripts/package <dactyl-core binary> built/dactyl-core-linux-x86_64.tar.gz`
  - `sh services/install/build-dist.sh built` fills `dist/releases/` (`dist/` is not in git)
  - `wrangler deploy` from this folder
- a deploy replaces every file under `/releases/`: versions that are not rebuilt are gone

## limits

- linux x86_64 only, and the 0.1.23 binary needs glibc 2.39 or newer (it was built on one arch machine, not in ci)
- nothing is signed: the script checks sha256 values that come from the same host
- the counter can miss a fetch when two arrive in the same instant (kv has no atomic add)
- worker assets cap a file at 25 MiB, and the window app archive is 23.6 MiB
- the window app still shows Herdr's name in places Dactyl's files do not cover

## what was checked

- `sh -n install.sh`, `node --check worker.js`
- `build-dist.sh` run on this machine with the 0.1.23 archive: it wrote the same file set and manifests as the hand-built release
- the release workflow has not run yet
- the live command, run with `HOME` set to an empty folder: dactyl-core 0.1.23 and herdr-app 0.1.21 installed, `~/.herdr-app-dactyl` filled, `dactyl-app` and `dactyl.desktop` written, `/count` went up by one
- not checked: starting the window from `dactyl-app`, a machine other than the one that built the binary
