# platforms and theming

_how dactyl looks native on macos and ios, and fits a linux user's theme_

decided in discussion on 2026-12-17. toolkit details marked "not verified" need a check before work starts.

## decision

a shared rust core with a native ui shell per platform. no single cross-platform toolkit.

- macos and ios: swiftui
- linux: gtk4 with libadwaita
- the terminal view is the same gpu renderer on every platform, embedded in each shell
- the rust core is exposed to swift through generated bindings (uniffi)

this replaces an earlier suggestion to use gpui. gpui draws everything itself, so it cannot use apple's glass materials and does not follow linux system theming.

ghostty is built this way (swift on macos, gtk on linux, shared core). how rex is built has not been confirmed.

## apple

- liquid glass applies to chrome only: sidebar, toolbar, tab bar, the device switcher menu, the phone's bottom bar
- terminal panes stay opaque so text contrast holds
- standard system containers bring glass with them
- custom glass shapes need the newer swiftui glass apis (names and minimum os version not verified)
- older os versions fall back to the standard blurred materials
- one swift codebase covers mac, iphone and ipad

## linux

- dark or light, accent color and contrast preference come from the desktop settings portal (gnome and kde)
- fonts and text scaling follow the system
- terminal colors and font come from a user theme file, with import from common terminal theme formats
- optional user css override for the chrome
- limit: libadwaita does not apply arbitrary gtk themes. a kde user gets an adwaita-shaped window with their accent color, not breeze. a qt shell would fix that and is not planned.

## what this does to the design

- tokens become roles, not fixed colors: window, sidebar, pane, selection, needs-you, done, failed
- each platform maps roles to its own values
- the current dark palette becomes the built-in "dactyl" theme and the fallback
- status colors stay fixed everywhere, since they carry meaning
  - needs you `#FF7A59`
  - done `#6FCF97`
  - failed `#F2615A`
- layout, spacing, type scale and the six status indicators are the same on every platform
- only materials and control styling differ

## cost

- two ui codebases; the sidebar, tabs, settings and palette are built twice
- the terminal, protocol and logic are built once
- every new screen needs a check on both platforms
- the phone app is native ios; android or web would be a separate later effort

## order

1. linux gtk shell
2. macos shell
3. ios

## not yet drawn

- the workspace with macos glass chrome
- the workspace on gnome in a light theme with a non-blue accent
