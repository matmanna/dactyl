# bridge slot

- a folder given as `phone-test up --bridge <folder>` is copied to `/opt/bridge` inside the sandbox
- `phone-test up --rex` builds one for rex clients with `compat/rex-serve/phone-slot.sh`

## what the folder may hold

- `bin/`: programs, linked into `/usr/local/bin`, so they are on `PATH` for ssh commands
- `start`: an executable run once as the guest user after dactyl-core and the agents are up
  - it must return; put long running work in the background
- `needs`: host paths to copy into the sandbox, one per word
  - `python3` copies the interpreter and its standard library, without installed packages

## what the sandbox does not give it

- no outbound network and no inbound port other than ssh
- the loopback interface is down
- a bridge that listens on a port needs a second forward added to `phone-test`
