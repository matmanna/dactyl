# browser

_web pages in a pane, next to the terminals that serve them_

`dactyl-browser` is a terminal program. a headless chrome or chromium draws the page, the pane shows each frame as a picture, and the mouse and keys go back to the page. it is a block type, so the window lists it with the other blocks.

## what it does

- open it
  - `Open Browser` in the command palette, or `Blocks` in a pane's `...` and right-click menus
  - `dactyl browser [ADDRESS]` from a terminal: splits a browser pane to the right, or hands the page to a browser that is already open
  - `Open` on a port in the ports list, and a link in quick look, use the browser pane in the shown tab, or split a new one
    - `Open links in a browser pane` in settings turns that off, and links go to your own browser again
    - a session on another machine always uses your own browser
- the pane
  - one row with back, forward, reload (stop while a page loads), the address and `+` for a new tab
  - a row of tabs above it once there are two
  - the buttons are small pictures drawn in the terminal's text colour, at the size of its cells, and the address has a faint background mixed from the terminal's two colours
  - the pane's title is the page's title, so the pane header and the tab show it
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
| alt-left, alt-right | back, forward |
| ctrl-r, f5 | reload |
| ctrl-t | new tab |
| ctrl-w | close the tab, and the browser with its last one |
| ctrl-pageup, ctrl-pagedown | previous, next tab |
| ctrl-q | quit |
| ctrl-c, ctrl-x | also copy the page's selection to your clipboard |

- every other key goes to the page
- text pasted into the pane is typed into the page

## what you need

- chrome, chromium, brave or edge on `PATH`, or its path in `DACTYL_BROWSER_CHROME`
- a terminal that shows kitty graphics pictures. dactyl's window does; elsewhere the pane says that it cannot draw pages
- python 3

## when a pane stays empty

- `dactyl browser --check` (or `dactyl-browser check`) prints which chromium was found, the pane's size, and what the terminal answered: cell size, whether it shows pictures, its two colours
- it then draws an orange block. no block means the terminal does not draw pictures there, whatever it answered

## where things are kept

- the profile (cookies, logins, history): `~/.local/state/dactyl/browser/profile`, or under `XDG_STATE_HOME`
  - one browser pane uses it at a time. a second pane gets a spare profile that is removed when it closes
- one socket per browser in `$XDG_RUNTIME_DIR/dactyl-browser/`, in a folder only you can open. `dactyl-browser open URL` talks to it
- `DACTYL_BROWSER_SCALE` sets how many pixels a page pixel takes. unset, it is 2 when a cell is 28 pixels high or more, else 1

## not there yet

- file choosers, downloads, http sign-in prompts and permission prompts: nothing handles them
- every frame is a png, and a frame rate on video or heavy animation has not been measured
- closing the window and opening it again with a browser pane in it has not been tried. the server does not keep pictures, so the page comes back only when the browser draws again
- chromium's own pages (`chrome://`) open only when you type them

## tests

- `python3 -B clients/linux/browser/test.py`: keys, mouse, addresses and picture bytes, with no browser
- `python3 -B clients/linux/browser/real-test.py`: a real chromium in a pty, against pages the test serves. skips itself when none is installed
- `node clients/linux/tools/test-web.mjs`: where the window sends a link

## code map

- `dactyl-browser`: the program: the rows, input, tabs, the socket
- `draw.py`: the buttons' shapes, and a png writer
- `chrome.py`: starts chromium and speaks the devtools protocol over its pipe
- `termio.py`: what the terminal sends as events, picture bytes, addresses
- `../shared/dactyl-web.js`: the window's side, used by ports and quick look
- `compat/rex-cli/rex`: the `dev.dactyl.browser` block type and `dactyl browser`
