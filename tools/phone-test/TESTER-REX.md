# help me test a phone app (rex)

- the machine you connect to is a throwaway with made-up projects. it gets deleted after
- **type nothing private**: no passwords, keys, names or anything you would not show me
- about 15 minutes
- it is not a real rex server: it is our own stand-in, unaffiliated with superlogical
- **we have not seen either app connect to it yet.** if it fails at the first step, that is a useful result

## set up, first choice: rex

- needs an iphone on ios 26 or later
- install **rex** by superlogical from the app store: https://apps.apple.com/app/id6813649254
- in its settings, open the ssh key (their docs put it under remote hosts), create one, and copy the public key
  - it starts with `ssh-` or `ecdsa-`. send it to me
- wait for me to send you a host, port and host key
- if i send a tailscale address, turn tailscale on first
- add a host by address: `ssh://guest@HOST:PORT`, with the host and port i sent
- if ios asks to find devices on your local network, allow it
- if the app shows a host key fingerprint, check it matches mine. stop if it does not
- if it asks for a password, do not type one. screenshot it and tell me
- do not use pairing or a qr code: this machine has none

## set up, second choice: heeler

only if i ask you to, or rex will not connect.

- install **heeler** 0.1.25 or later: https://apps.apple.com/us/app/id6797263135
- in hosts, tap **+** (or **add manually**), enter the address and user `guest`; the port is under **more options**
- choose **device key**, copy the public key line, and send it to me
- once i say it is ready: tap **connect**, check the fingerprint matches mine, then **trust and continue**

## try these, answer yes or no

1. does it connect without asking for a password?
2. do you see `lantern-api`, `teapot-web`, `paperkite-app`, `moss-garden` and `orbit-docs`?
3. open builder (in lantern-api). can you read the text, ending in `allow it? (y/n)`?
4. does the app mark builder or planner as needing you?
5. in builder, type `y` and press enter. does it say the build finished?
6. in planner (teapot-web), answer `2`. does it say it is using blue?
7. in helper (orbit-docs), type `hello` and press enter. does it repeat it?
8. in reporter (moss-garden), can you scroll up to `line 001`?
9. watch runner (paperkite-app) for a minute. does the screen change by itself?
10. lock the phone for a minute and unlock. is it still connected, or does it come back by itself?
11. can you start a new terminal, run `ls`, and close it again?
12. try to delete the whole orbit-docs session. is it still there afterwards? (it should be: this is turned off here)

- ignore helper's line about rotating the phone: the terminal keeps one size here
- if the app offers to undo a close, it will not work here

## send me

- your answers, and one line on anything odd
- which app, its version, your phone model and ios version
- screenshots of:
  - the list of sessions
  - builder asking you something
  - any error, with the screen you were on before it
- the time you tried, so i can find it in the log
- do not use the app's feedback form for this, send them to me
