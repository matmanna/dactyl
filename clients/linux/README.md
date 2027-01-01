# dactyl linux client

_dactyl's layout, themes and mods for herdr-app_

## folders

- `layout/`: window layouts (plain, glass, frost)
- `theme/`: themes
- `mods/`: one folder per mod
- `shared/`: code every mod uses; setup copies it into each mod
- `browser/`: the browser pane, a terminal program
- `icons/`, `programs.json`: program tiles and entries
- `keys.json`: key bindings merged into the app home
- `setup/`: install, start, glass and migration scripts
  - `assets.py` copies all of the above into the app home; `install.sh` and `run-dactyl.sh` both use it
  - `small-icons.py` writes the smaller program tiles a zoomed-out window draws into the app home
- `tools/`: icon build scripts and node tests
- motion lives in `shared/dactyl-motion.js`; every animation a mod adds must stop under reduce motion
- periodic work goes through `repeat()` from `shared/dactyl-repeat.js`: it skips its turns while the window is hidden, and `wake()` in render makes up for one
- a vertical list gets elastic ends from `shared/dactyl-scroll.js`: `new Elastic()` in init, `attach()` on the scroll area, `rows()` around its children
- `scrollbar(id, area)` in `shared/dactyl-scrollbar.js` gives that area its scrollbar. keep top and bottom padding inside the area's children
- a text field is made with `newField()` and drawn with `field()` from `shared/dactyl-field.js`, which bring its right-click menu, undo and redo
- on/off controls are `switchControl()` from `shared/dactyl-switch.js`
- `assets/`: app icon and other files setup copies

## install

- `clients/linux/setup/install.sh` installs into `~/.herdr-app-dactyl`
  - `--home PATH` picks another folder, `--no-switch` leaves the layout as it is
  - `--apply` installs into your real `~/.config/herdr-app`
  - it also runs `setup/resume.py` and links the `dactyl` command into `~/.local/bin`

## run

- `clients/linux/setup/run-dactyl.sh` starts a separate window on dactyl-core
- `DACTYL_CORE_KIND=herdr clients/linux/setup/run-dactyl.sh` starts it on herdr-core, sharing terminals with a herdr window
- each start checks the size and times of every shipped file and of its copy in the app home
  - all the same as after the last install: nothing is copied. anything else, such as an update, an edited file or a missing copy: everything is copied again
  - layouts, keys and programs are merged at every start, since they also hold your own changes
  - `dactyl/installed-files` in the app home is the record. delete it to have everything copied at the next start
- `setup/dactyl.desktop` is a launcher entry: replace `/path/to/dactyl` before copying it to `~/.local/share/applications/`
