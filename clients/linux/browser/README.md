# browser

_web pages in a pane, next to the terminals that serve them_

`dactyl-browser` is a terminal program. a headless chrome or chromium draws the page, the pane shows each frame as a picture, and the mouse and keys go back to the page. it is a block type, so the window lists it with the other blocks.

## what it does

- open it
  - `Open Browser` in the command palette, or `Blocks` in a pane's `...` and right-click menus
  - a right click on a pane header's split buttons or on the new tab button, then `Browser`
  - `dactyl browser [ADDRESS]` from a terminal: splits a browser pane to the right, or hands the page to a browser that is already open in the same tab, else in the same worktree or folder
  - ctrl-click on a link in a terminal, `Open` on a port in the ports list, and a link in quick look, use the browser pane in that tab, or split a new one
    - `Open web links in` in settings > terminal has other choices, and lists of sites that always go to your own browser or to a pane. they are in `~/.config/dactyl/links.json`, and `dactyl links` shows them
    - a session on another machine always uses your own browser
- the pane
  - one row with back, forward, reload (stop while a page loads), the address and `+` for a new tab
  - a row of tabs above it once there are two
  - the buttons are small pictures drawn in the terminal's text colour, at the size of its cells, and the address has a faint background mixed from the terminal's two colours
  - the pane's title is the page's title, so the pane header and the tab show it
  - it runs `dactyl page state` when a page starts and stops loading, for the spinner in the header. a load that ends within 0.3 seconds is left out
- addresses
  - `localhost:3000`, an ip address or `name.localhost` open over http
  - any other bare host opens over https, and a path that starts with `/` opens as a file
  - an address handed over by another program is opened only when it is http, https or a file
- pages see an ordinary chrome: headless chromium names itself `HeadlessChrome`, and some sites then serve an empty page, so that word is taken out of the user agent
- a page's `alert` and `confirm` wait in the address row: enter or `y` for ok, esc or `n` for cancel

## keys

| key | does |
| --- | --- |
| ctrl-l, f6 | type an address |
| alt-comma, alt-period | back, forward. alt-left and alt-right too, once the window's shortcuts for them are removed |
| ctrl-r, f5 | reload |
| ctrl-t | new tab |
| ctrl-w | close the tab, and the browser with its last one |
| alt-pageup, alt-pagedown | previous, next tab. ctrl-pageup and ctrl-pagedown too, once the window's shortcuts for them are removed |
| ctrl-q | quit |
| ctrl-c, ctrl-x | also copy the page's selection to your clipboard |

- dactyl's window takes alt-left, alt-right, ctrl-pageup and ctrl-pagedown for its own panes and tabs, so by default they do not reach the browser there
  - removing them in settings > keyboard gives them to the browser, and to every other program in a terminal
- every other key goes to the page
- text pasted into the pane is typed into the page

## config

- in the window: settings > blocks > browser has the browser, the logins and the sites. `Browser settings` in the palette and `Options` beside `Browser` in a pane's menus open it
- from a terminal
  - `dactyl block settings dev.dactyl.browser` shows them, with `--json` also the schema the window draws them from
  - `dactyl block settings dev.dactyl.browser sites "github.com, example.com"` changes one
  - `clients/linux/browser/dactyl-browser config` and `config set KEY VALUE` do the same without the `dactyl` command, and `set` also takes `primary_profile`
  - a wrong value is refused and nothing is written. keys it does not know stay in the file
- `~/.config/dactyl/browser.json`, or under `XDG_CONFIG_HOME`. read when a browser pane starts
- no file means the defaults. a part that is wrong gets its default, and the address row says which until you press enter

```json
{
  "browser": "helium",
  "profile": "primary",
  "sites": ["github.com", "*.example.com"]
}
```

- `browser`: `auto` (default), `chrome`, `chromium`, `brave`, `edge`, `helium`, or an absolute path
  - `auto` takes the first one installed, in that order
  - `DACTYL_BROWSER_CHROME`, then `CHROME`, win over the file
  - one that is not installed: `auto` with `own`
- `profile`: whose logins the pane has
  - `own` (default): the pane's own profile, apart from your main browser
  - `primary`: the main browser's cookies for `sites`, copied each time a pane starts
- `sites`: the hosts `primary` copies
  - `example.com` is that host and every host under it, `*.example.com` only the hosts under it, `*` every site
  - empty with `"scope": "listed"`: nothing is copied
  - a site that signs in on a parent domain needs the parent: `google.com`, not `mail.google.com`
- `scope`: `listed` copies `sites`, `all` copies every site and leaves the list as it is
  - absent: `listed` when there are `sites`, else `all`
- `primary_profile`: the main browser's profile folder, when it is not the `Default` profile of the browser in use

what `primary` does:

- copies the cookie file, drops every row of a site that is not listed, and lets the pane's browser decrypt the rest with your keyring
  - the main browser can stay open, and nothing is written to its folder
  - the unfiltered copy is only ever in `$XDG_RUNTIME_DIR/dactyl-browser/` (under `~/.local/state/dactyl/browser/` when that is unset), and is removed before the browser starts
- uses its own profile folder, and replaces all cookies in it at each start. a login made in the pane is gone the next time
- copies cookies only: no local storage, passwords, history or extensions. a site that keeps its login elsewhere stays signed out
- leaves out cookies that end when the main browser closes
- works between two copies of the same browser. chrome's cookies do not open in helium, or helium's in chrome
- needs the same keyring as the main browser. when the cookies cannot be decrypted the address row says so
- cookies the main browser got in the last half minute may not be in its file yet

## what you need

- chrome, chromium, brave, edge or helium on `PATH`, or its path in `DACTYL_BROWSER_CHROME`
- a terminal that shows kitty graphics pictures. dactyl's window does; elsewhere the pane says that it cannot draw pages
- python 3

## when a pane stays empty

- `dactyl browser --check` (or `dactyl-browser check`) prints which chromium was found, the pane's size, and what the terminal answered: cell size, whether it shows pictures, its two colours
- it then draws an orange block. no block means the terminal does not draw pictures there, whatever it answered

## where things are kept

- the profile (cookies, logins, history): `~/.local/state/dactyl/browser/profile`, or under `XDG_STATE_HOME`. with `primary` it is `primary` next to it
  - one browser pane uses it at a time. a second pane gets a spare profile that is removed when it closes
- one socket per browser in `$XDG_RUNTIME_DIR/dactyl-browser/`, in a folder only you can open. `dactyl-browser open URL` talks to it
  - it takes `open`, `reload` and `address`, as [a block that shows pages](../../../site/content/docs/plugins.mdx) describes
- `DACTYL_BROWSER_SCALE` sets how many pixels a page pixel takes. unset, it is 2 when a cell is 28 pixels high or more, else 1

## not there yet

- file choosers, downloads, http sign-in prompts and permission prompts: nothing handles them
- every frame is a png, and a frame rate on video or heavy animation has not been measured
- closing the window and opening it again with a browser pane in it has not been tried. the server does not keep pictures, so the page comes back only when the browser draws again
- chromium's own pages (`chrome://`) open only when you type them

## tests

- `python3 -B clients/linux/browser/test.py`: keys, mouse, addresses and picture bytes, with no browser
- `python3 -B clients/linux/browser/test_config.py`: `browser.json`, the choice of browser, `dactyl-browser config` and the cookie copy, with no browser
- `python3 -B clients/linux/browser/real-test.py`: a real chromium in a pty, against pages the test serves. skips itself when none is installed
- `node clients/linux/tools/test-web.mjs`: where the window sends a link
- `node clients/linux/tools/test-settings-blocks.mjs`: the blocks section of settings, against the real command and a scratch config folder

## code map

- `dactyl-browser`: the program: the rows, input, tabs, the socket
- `draw.py`: the buttons' shapes, and a png writer
- `chrome.py`: starts chromium and speaks the devtools protocol over its pipe
- `config.py`: reads and writes `browser.json`, has the schema of its settings, and copies the main browser's cookies
- `termio.py`: what the terminal sends as events, picture bytes, addresses
- `../shared/dactyl-web.js`: the window's side, used by ports, quick look and link clicks
- `../../../compat/rex-cli/weblinks.py`: `links.json`, the rules, and the sockets of panes that show pages
- `../mods/dactyl-links/`: takes a ctrl-click on a web link in a terminal. the layouts name it in `link_handlers`
- `../mods/dactyl-settings/rows-blocks.js`: the blocks section of settings. it draws any block type that has a `settings_schema`
- `compat/rex-cli/rex`: the `dev.dactyl.browser` block type, `dactyl browser` and `dactyl block settings`
