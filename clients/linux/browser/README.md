# browser

_web pages in a pane, next to the terminals that serve them_

`dactyl-browser` is a terminal program. a headless chrome or chromium draws the page, the pane shows each frame as a picture, and the mouse and keys go back to the page. it is a block type, so the window lists it with the other blocks.

## what it does

- open it
  - `Open Browser` in the command palette, or `Blocks` in a pane's `...` and right-click menus
  - a right click on a pane header's split buttons or on the new tab button or the sidebar's `+`, then `Browser`
  - `dactyl browser [ADDRESS]` from a terminal: splits a browser pane to the right, or hands the page to a browser that is already open in the same tab, else in the same worktree or folder
  - ctrl-click on a localhost link in a terminal, `Open` on a port in the ports list, and a localhost link in quick look, use the browser pane in that tab, or split a new one. other links open your own browser
    - `Links that open in a browser pane` in settings > terminal has other choices: none, listed sites or all, and whether a link may open a new pane. they are in `~/.config/dactyl/links.json` (or under `XDG_CONFIG_HOME`), and `dactyl links` shows them
    - a session on another machine always uses your own browser
- the pane
  - one row with back, forward, reload (stop while a page loads), the address, pick element, screenshot, devtools and `+` for a new tab
  - a row of tabs above it once there are two
  - the buttons are small pictures drawn in the terminal's text colour, at the size of its cells. back and forward are faint when there is nowhere to go
  - the address shows the host in the text colour and the rest dimmer, without `http://` or `https://`. it gets a background under the mouse and while you type in it
  - a narrow pane drops pick element, screenshot and devtools, then forward, then `+` and reload, then back, and keeps the end of the host
  - the page has round corners and a thin line around it, and no scrollbar
  - a line over the page grows while it loads
  - the toolbar follows a theme change within about a second, and pages are told whether the pane is dark or light
  - the pane's title is the page's title, so the pane header and the tab show it
  - it runs `dactyl page state` when a page starts and stops loading, for the spinner in the header. a load that ends within 0.3 seconds is left out
- addresses
  - `localhost:3000`, an ip address or `name.localhost` open over http
  - any other bare host opens over https, and a path that starts with `/` opens as a file
  - an address handed over by another program is opened only when it is http, https or a file
- a page that does not open: the pane says why, with `Try again` (enter works too). a page that crashed says so, with `Reload`
  - chromium's own page stays for a certificate it does not trust
- after a restart of dactyl-core or a reboot
  - a browser that was open is there again in its pane, with its tabs in their order and the same one in front. a page loads once its tab is shown
  - the tabs are saved when they change, at most every 3 seconds, as many as fit in 8 kb, those closest to the one in front first
  - scroll position, back and forward, and what was typed into a page are not saved
  - a second browser pane had a spare profile, and comes back with a new one, so signed out
  - a browser that was closed stays closed. devtools do not come back: their pane has a shell
  - what is saved of an address
    - `http`, `https` and files on this computer. a tab with another address (`data:`, `view-source:`, `chrome:`) is left out
    - never the name and password in front of a host
    - no part of the query when the name of one part looks like a credential (`token`, `code`, `sig`, `state`, `auth`...). else without the parts whose value looks like a key, holds another address, or has an `=` or `@`
    - what follows `#` only when it is a plain word or a route such as `#/rooms`
    - only the site, when the path has something that looks like a key, or comes after a word such as `reset`, `invite`, `login` or `verify`. a uuid, and a commit after `commit` or `blob`, stay
    - of a file only its path
    - it goes by looks, so a short secret under a harmless name is saved
    - this is the list of tabs only. chromium's history, in the kept profile, has whole addresses
- sharpness
  - a page pixel takes as many pixels as the cell is high, over 18, from 1 to 2, so the page's text grows with the terminal's
  - from 1.5 on, a page that scrolls or moves is drawn with one pixel per page pixel, and with all of them once it has been still for a quarter of a second (0.6 after a key)
  - a page that keeps changing by itself, such as one with a clock, stays at one pixel per page pixel after a few changes, until it is still for three seconds
- a page that keeps moving by itself
  - every picture for 10 seconds after a key, a press or the wheel, for 2 seconds after the pointer moves over it, and for up to 10 seconds while it loads
  - every picture too while a page tool runs or a screenshot is made
  - then at most 30 a second, until nobody has touched the pane for 2 minutes
  - then 4 a second. also as soon as the window says that another pane has the focus
  - a video that plays and is not muted keeps up to 30 a second for 10 minutes, also beside another pane. one in a frame counts too, except a frame of another origin that chromium runs in the page's own process, such as another port of the same host
  - a page that is still and changes now and then is drawn at once
- with no window
  - no pictures from 2.5 seconds on. 10 seconds later the page is hidden, like one in a tab at the back of a browser: it stops drawing, and chromium runs its timers less often
  - it keeps its connections. it is not frozen, so what its server sends still reaches it
  - a page tool, a screenshot and an address handed over still work, and a window that comes back shows the page again
- pick element: the element under the mouse gets an outline, a click picks it, and the agent beside the pane gets its selector, text, html and picture
  - the click never reaches the page: the pane tells the picker where the pointer is, and sends the page no mouse events meanwhile
- screenshot: the visible page, or the full page, saved and given to that agent
- with no agent beside the pane, the text or the path is copied and the address row says so
- devtools: chromium's own, in a pane to the right of the page. console, network, elements with styles, sources and the rest
  - f12, the `</>` button, `Toggle devtools` in the command palette and in the pane's `...` and right-click menus, or `dactyl page devtools`. the same again closes them
  - they follow the page to another address and through a reload, and show the devtools of the tab in front. each tab has its own
  - picking an element, the outline of it and stopping at a breakpoint happen in the page's pane
  - they fill their pane. docking is off, so the key and the command for it do nothing
  - they close with the page's pane. closing their pane leaves the page as it is
  - the page's browser draws them, so they cost nothing while they are closed
- for an agent beside the page, with devtools open or closed
  - `dactyl page console` prints the newest messages of the console with their place in the source
  - `dactyl page network` lists the requests, `--request N` prints one of them, and `--reload` loads the page again to record all of them
  - control characters are taken out of what a page wrote, and a message cannot start a line of its own
  - these read `(hidden)`: request bodies, headers and parameters whose names look like credentials (`Cookie`, `?token=...`), and in an address the name and password and what follows `#`, except a route such as `#/rooms`. `--request N --private` prints them for one request
  - it goes by names, so a secret under another name, or in the path of an address, is printed
  - response bodies and the text of console messages are printed as they are
- your own page tools: a javascript file each, in `~/.config/dactyl/page-tools/`
- a page's own copy button fills your clipboard, for five seconds after a press or a key in the page
- pages see an ordinary chrome: headless chromium names itself `HeadlessChrome`, and some sites then serve an empty page, so that word is taken out of the user agent
- a page's `alert` and `confirm` wait in the address row: enter or `y` for ok, esc or `n` for cancel

## keys

| key | does |
| --- | --- |
| ctrl-l, f6 | type an address |
| alt-comma, alt-period | back, forward. alt-left and alt-right too, once the window's shortcuts for them are removed |
| ctrl-r, f5 | reload |
| alt-shift-c | pick an element, or stop picking. ctrl-shift-c too, once the window's shortcut for it is removed |
| f12 | open or close devtools. ctrl-shift-i too, once the window's shortcut for it is removed |
| ctrl-t | new tab |
| ctrl-w | close the tab, and the pane with its last one |
| alt-pageup, alt-pagedown | previous, next tab. ctrl-pageup and ctrl-pagedown too, once the window's shortcuts for them are removed |
| ctrl-q | quit, and close the pane |
| ctrl-c, ctrl-x | also copy the page's selection to your clipboard |

while an address is typed:

| key | does |
| --- | --- |
| ctrl-c, ctrl-x | copy or cut what is selected. ctrl-insert copies too |
| ctrl-shift-v, shift-insert | the window's paste: line breaks and the spaces around it are left out, and enter opens it |
| shift with left, right, home, end | select. with alt, left and right go by word. with ctrl too, once the window's shortcuts for them are removed |
| ctrl-a | select all |
| ctrl-w, ctrl-backspace | delete a word, or what is selected |

- a click selects the whole address, the next one places the cursor. a drag selects, a double click takes a word, a triple click all of it
- ctrl-v does nothing there: the browser never reads your clipboard, and the window gives it the text only with its own paste keys
- dactyl's window takes alt-left, alt-right, ctrl-pageup and ctrl-pagedown for its own panes and tabs, so by default they do not reach the browser there
  - removing them in settings > keyboard gives them to the browser, and to every other program in a terminal
- in the devtools pane f12, ctrl-w and ctrl-q close it, ctrl-shift-i too once the window's shortcut for it is removed, and every other key goes to the devtools
- `ctrl-w` and `ctrl-q` close the pane only when it was opened for the browser. a browser started in a shell gives the shell back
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

## page tools

- `pagetools.py` runs a script in the page and hands on its json. the element picker is one such script, `pick.js`
- a script is one function that gets `page`. it runs in an isolated world: it sees the page's elements and not its variables
- `page.on("move" | "click", (x, y) => {})`: the pointer, in the page's pixels
- `page.on("end", () => {})`: the tool is over, by its result, escape, another tab or a new page
- `page.element = el`: the element the result is about. the pane adds a picture of it
- the result is json of at most 200000 characters
- one tool runs at a time, and the page gets no clicks or keys while it does. the wheel still scrolls
- a file in `~/.config/dactyl/page-tools/` (or under `XDG_CONFIG_HOME`) goes the same way. `links.js` is `Links` in the palette and `dactyl page tool links` in a terminal

## what you need

- chrome, chromium, brave, edge or helium on `PATH`, or its path in `DACTYL_BROWSER_CHROME`
  - on macos also their apps in `/Applications` and `~/Applications`
- a terminal that shows kitty graphics pictures. dactyl's window does; elsewhere the pane says that it cannot draw pages
- python 3

## when a pane stays empty

- `dactyl browser --check` (or `dactyl-browser check`) prints which chromium was found, the pane's size, and what the terminal answered: cell size, whether it shows pictures, its two colours
- it then draws an orange block. no block means the terminal does not draw pictures there, whatever it answered

## where things are kept

- the profile (cookies, logins, history): `~/.local/state/dactyl/browser/profile`, or under `XDG_STATE_HOME`. with `primary` it is `primary` next to it
  - one browser pane uses it at a time. a second pane gets a spare profile that is removed when it closes
- screenshots: `Dactyl` in your pictures folder (`XDG_PICTURES_DIR`, from the environment or `~/.config/user-dirs.dirs`, else `~/Pictures`)
- pictures of picked elements: `~/.local/state/dactyl/browser/picked`, or under `XDG_STATE_HOME`. the newest 20 are kept
- one socket per browser in `$XDG_RUNTIME_DIR/dactyl-browser/` (in `~/.local/state/dactyl/browser/dactyl-browser/` when that is unset), in a folder only you can open. `dactyl-browser open URL` talks to it
  - it takes `open`, `reload` and `address`, as [a block that shows pages](../../../site/content/docs/plugins.mdx) describes
  - `pick`, `screenshot` and `tool` are for `dactyl page`. they answer when the tool is done, and closing the connection stops it
  - `devtools`, `console`, `network` and `request` are for `dactyl page` too
  - the devtools pane joins with `devtools-pane`. over that connection it gets the pictures of the devtools and sends them the mouse and keys. it reaches the devtools pages only, not the page
  - no port is opened for devtools, on any address
- `DACTYL_BROWSER_SCALE` sets how many pixels a page pixel takes. unset, it follows the cell height, from 1 to 2

## not there yet

- file choosers, http sign-in prompts and permission prompts: nothing handles them
- downloads: the pane says nothing about them, and chromium saves the file in `~/Downloads`
- a list a page opens from a `<select>`, and date and colour pickers, do not show
- a key held down reaches the page as presses, so a game that waits for its release does not work
- no menu on a right click, and no find in page
- devtools: lists such as the network throttling one do not show, as in a page. the device toolbar, saving a file (such as a har) and choosing a folder do nothing
- `dactyl page console` and `network` leave out frames of another site, which chromium runs apart from the page. devtools show them
- a pane behind another tab still draws a page that moves, 4 times a second once nobody has touched it for 2 minutes, since the window does not tell a program that its pane is hidden. with the window closed it stops
- on cells 27 pixels high or more, a page is softer while you type or scroll, until it has been still for a moment
- chromium's own pages (`chrome://`) open only when you type them

## tests

- `python3 -B clients/linux/browser/test.py`: keys, mouse, addresses and picture bytes, with no browser
- `python3 -B clients/linux/browser/test_config.py`: `browser.json`, the choice of browser, `dactyl-browser config` and the cookie copy, with no browser
- `python3 -B clients/linux/browser/real-test.py`: a real chromium in a pty, against pages the test serves. skips itself when none is installed
- `python3 -B clients/linux/browser/real-comeback-test.py`: the same on a dactyl-core of its own that loses its programs. needs `dcore` on `PATH`; `tools/check.sh compat-serve` runs it
- `python3 -B clients/linux/browser/real-devtools-test.py`: the same for devtools: a page and its devtools in two ptys
- `node clients/linux/tools/test-web.mjs`: where the window sends a link
- `node clients/linux/tools/test-settings-blocks.mjs`: the blocks section of settings, against the real command and a scratch config folder

## code map

- `dactyl-browser`: the program: the rows, input, tabs, the socket
- `devtools.py`: opens the devtools page, and passes its pictures and input between the page's program and the devtools pane
- `pagelog.py`: the page's console and requests for `dactyl page console` and `network`, and how they are printed
- `draw.py`: the buttons' shapes, and a png writer
- `chrome.py`: starts chromium and speaks the devtools protocol over its pipe
- `config.py`: reads and writes `browser.json`, has the schema of its settings, and copies the main browser's cookies
- `comeback.py`: the command dactyl-core runs after a restart (OSC 7577), and what of an address goes in it
- `termio.py`: what the terminal sends as events, picture bytes, addresses
- `../shared/dactyl-web.js`: the window's side, used by ports, quick look and link clicks
- `../../../compat/rex-cli/weblinks.py`: `links.json`, the rules, and the sockets of panes that show pages
- `../mods/dactyl-links/`: takes a ctrl-click on a web link in a terminal. the layouts name it in `link_handlers`
- `../mods/dactyl-settings/rows-blocks.js`: the blocks section of settings. it draws any block type that has a `settings_schema`
- `compat/rex-cli/rex`: the `dev.dactyl.browser` block type, `dactyl browser` and `dactyl block settings`
