# glass on macos and linux

_how to get a liquid glass look in a gpui app on both platforms, and where it falls back_

added 2026-12-17 at the owner's request: glass should be available on linux and mac where possible.

nothing here has been built or tested. api and protocol names marked "not verified" need a check before work starts.

## the goal

- chrome is glass: sidebar, top bar, tab strip, menus, the command palette, the device switcher
- terminal panes stay opaque, so text contrast holds
- the user can turn it off, and it turns itself off where the platform cannot do it

## why it takes work

- gpui draws the whole window itself, so the system does not apply its glass material to anything
- "liquid glass" has two parts
  1. what is behind the window shows through, blurred (needs the os compositor)
  2. the glass shape itself: edge highlights, slight refraction, tint (can be drawn by the app)
- part 2 is the same code on both platforms. part 1 differs per platform.

## design: one glass component, three backends

a `glass` setting on the layout or theme, per region: `off`, `blur`, `glass`.

### shared: the glass shader (both platforms)

- a gpui element that draws tint, an inner edge highlight, a soft shadow and a slight refraction of what is under it
- "what is under it" is the app's own content for floating pieces (palette, menus over panes), and the compositor's blurred backdrop for window-edge pieces (sidebar, top bar)
- this is what makes it read as glass instead of a plain blur
- herdr-app vendors its gpui backends, so a custom shader pass is possible in a fork; whether mods or layouts can request it without a fork is not verified

### macos backend

in order of preference:

1. host apple's own glass view behind the sidebar and top bar, with gpui drawing a transparent region over it
   - gives the real material, including how it reacts to the desktop behind
   - needs the newer appkit glass view (name and minimum macos version not verified)
   - needs a patch in the vendored macos backend to place a native view under gpui's content
2. fall back to the older blurred window background on earlier macos versions
   - gpui already has a blurred window background option (zed uses it)
3. opaque when "reduce transparency" is on in system settings

floating glass over the terminal (palette, menus) uses the shared shader, since a native view there would sit under gpui's own drawing.

### linux backend

linux has no system glass material. the backdrop blur depends on the compositor.

1. ask the compositor to blur behind the window's transparent regions
   - kde: the kwin blur protocol
   - a newer cross-compositor wayland protocol for background effects (name and which compositors support it not verified)
   - hyprland and similar: blur is set by the user's compositor rules, so the app only needs a transparent region and a documented rule
2. where the compositor offers nothing (gnome without an extension, most x11 setups), draw the glass shader over a solid tinted fill
   - still looks like glass at the edges, with no see-through
3. opaque when the user picks `off` or the desktop asks for high contrast

the user's own theme still applies: tint comes from the theme's window color and the desktop accent, so glass follows their colors.

## what the user gets, by platform

| platform | backdrop | glass edges and tint |
|---|---|---|
| macos with the new glass view | real system glass | system for sidebar and top bar, shader for floating pieces |
| older macos | system blur | shader |
| linux, kde | compositor blur | shader |
| linux, hyprland and similar | compositor blur, set by a user rule | shader |
| linux, gnome | none (solid tint) | shader |
| any, transparency off | opaque | none |

## the look to aim for

from rex's own ipad and iphone screenshots, and the owner's rejection of a first mockup that used a bright wallpaper and heavy see-through:

- the window is close to black; the backdrop shows as a faint tint, not as a picture
- the sidebar has no fill or divider of its own; it is the window glass
- panes are near-opaque dark cards with a large corner radius (about 18)
- controls are small glass pills and circles with a thin light edge: sidebar toggle, device switcher, active tab, the footer buttons
- the selected row is a soft lighter pill, not a bordered box
- the mockup is "Desktop workspace, Linux glass" in the paper file

## rules

- text on glass must keep 4.5:1 contrast against the worst case behind it; add a tint layer until it does
- no glass under terminal text
- no animation on the glass itself unless the user is moving something
- respect "reduce transparency" on macos and high contrast on linux
- one setting to turn it all off

## work, in order

1. shared glass shader as a gpui element, shown on the command palette (no compositor needed)
2. transparent sidebar and top bar regions in the dactyl layout
3. macos: blurred window background, then the native glass view patch
4. linux: kde blur protocol, then the cross-compositor protocol, then a documented hyprland rule
5. settings: per-region `off`, `blur`, `glass`, and the automatic fallbacks
6. contrast checks in both dark and light themes

## cost

- needs a herdr-app fork, or upstream acceptance of a glass option, because it touches the vendored gpui backends
- per-platform code on macos and for each linux compositor family
- gpu cost of blur and refraction; measure on integrated graphics before making it the default
- upkeep: apple may change its material, and linux protocols are still moving

## checks before starting

- the appkit glass view's name, minimum macos version, and whether it composites correctly under a metal-drawn view
- whether gpui's linux backend exposes the wayland surface so a blur region can be set
- which wayland background-effect protocol exists today and who implements it
- which compositor the owner runs, since that decides which linux path to build first
- whether a mod or layout can request a custom draw pass, or whether this must live in the app

## not planned

- real refraction of other windows on linux beyond what the compositor's blur gives
- glass on windows (not a target yet)

## first build, 2026-12-19

two extra layouts ship beside the plain one. both are picked in settings > look, where herdr-app lists layouts by itself.

- `dactyl glass`: `window_blur` on, translucent themes `dactyl-glass` and `dactyl-glass-light`
  - herdr-app's docs say blur works on macos, windows and some wayland compositors
  - on macos this is the system's behind-window blur. it is not apple's liquid glass material (no lensing or edge refraction); mods and layouts cannot ask for that
  - not run on macos yet
- `dactyl glass (no blur)`: the same look for desktops whose compositor does not blur. themes `dactyl-frost` and `dactyl-frost-light`
  - higher tint (chrome about 92 percent after stacking, terminal 92 percent), so the desktop shows faintly and text stays readable without blur
- how they are made
  - `clients/linux/setup/build-glass.py` writes both layouts and all four themes from `layout/dactyl.json`, `theme/dactyl.json` and `theme/dactyl-light.json`. run it after changing any of those
  - only `colors` tokens carry alpha. the theme's top-level `background` must stay `#rrggbb`; the app rejects the layout otherwise
  - `canvas` and `surface` are clear, `chrome` is a low tint because the layout node and the mod root both draw it
  - borders, hover and selected are white or black at low alpha so they work over any backdrop
- theme picker in the sidebar: in a glass layout it lists only that layout's themes; in the plain layout it hides them
- limits
  - a layout option cannot turn blur on, since `window_blur` is root only and options cannot change themes. that is why glass is a layout and not a switch
  - layout options (pane gaps and so on) are saved per layout, so they start at defaults in a glass layout
  - catppuccin, black and night have no glass variants
  - popups and the terminal keep a mostly solid fill

### corrections after trying it on niri, 2026-12-19

- `colors.background` is the window base. any alpha there tints every region again, so the glass themes set it fully clear
- the terminal paints its own fill from the theme's opaque top-level `background`. the glass layouts set `terminal_opacity` to 0 so the tinted pane (`well`) behind the text shows instead
- niri needs a window rule; the app's `window_blur` alone showed nothing there
  - `draw-border-with-background false`: without it niri fills a solid rectangle behind the window
  - `background-effect { blur true; xray false; }`: with xray left on, the blur showed a flat fill instead of the windows beneath
  - the rule matches app id `herdr-app`
- `herdr-app shot` cannot check any of this: it renders the app without the compositor
