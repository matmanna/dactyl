# security

## report a problem

- use github's [report a vulnerability](https://github.com/matmanna/dactyl/security/advisories/new) form
- do not open a public issue with exploit details
- include
  - `dcore --version`, your os, and whether the problem is local or remote
  - steps to reproduce and the impact you expect
- remove secrets from logs and examples

## what to expect

- only the latest release is supported
- there is no fixed response time

## scope

- dactyl-core, the window mods and setup scripts, the hooks, the installer at `get.dactyl.fly` and the docs site
- how core treats access and trust: [core/docs/security.md](core/docs/security.md)
- a problem that also exists in unchanged herdr-core or herdr-app should be reported to them too
