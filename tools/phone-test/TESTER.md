# help me test a phone app

- the machine you connect to is a throwaway with made-up projects. it gets deleted after
- **type nothing private**: no passwords, keys, names or anything you would not show me
- about 10 minutes

## set up

- install **herdr** by herdr.dev from the app store: https://herdr.dev/mobile/
- open it and start connecting a machine
- copy the public key the app shows (it starts with `ssh-`) and send it to me
- wait for me to send you a host, port and host key
- if i send a tailscale address, turn tailscale on first
- connect a machine:
  - host: what i sent
  - port: what i sent, usually `22870`
  - user: `guest`
- if ios asks to find devices on your local network, allow it
- if the app shows a host key fingerprint, check it matches mine. stop if it does not
- if it asks for a password, do not type one. screenshot it and tell me

## try these, answer yes or no

1. does it connect and show a list of agents?
2. are the ones that need you (builder, planner) at the top?
3. open builder and answer `y`. does it say the build passed?
4. open planner and answer with a number. does it use your choice?
5. open helper, type `hello` and press enter. does it repeat it?
6. open reporter. can you scroll up to `line 001`?
7. in helper, turn the phone sideways. does it print a new size and still look right?
8. in helper, attach a photo of something dull (a wall). does it report a file size?
9. lock the phone for a minute and unlock. is it still connected, or does it reconnect by itself?
10. do you see spaces such as `lantern-api` and `moss-garden`?
11. can you start a new terminal and run `ls`?
12. leave the app open. does runner change between working and done?

## send me

- your answers, and one line on anything odd
- your phone model, ios version and app version
- screenshots of:
  - the list of agents
  - a terminal that is asking you something
  - the spaces screen
  - any error, with the screen you were on before it
- do not use the app's feedback form for this, send them to me
