# design

_decisions made while drawing dactyl in paper, with the reasons_

source: the design sessions on 2026-12-17 and the project owner's feedback in them. the paper file is https://app.paper.design/file/01MA2YBP7AAYSGJ4DGASZQHSNN

## direction

- rex's simplicity and polish, herdr's extensibility
- craft bar named by the owner: rex, ghostty, things 3
- rex's in-app screenshots are the structural reference, more than stock herdr
- terminals take the room; chrome stays small
- status is quiet unless something needs the person
- power features sit behind the command palette, not in the main window

## rules followed

- neutrals plus one accent; no purple or indigo default, no gradient blobs in the ui
- no decorative labels above headers
- badges only for exceptional or changing states
- nothing animates unless work is in flight
- no nested cards
- one icon set
- copy is about the user's task, never the stack

## decisions

- a persistent "Studio" sidebar, as in rex
  - an earlier layout with no sidebar and a title bar switcher was rejected
- sidebar groups: machine, then project, then sessions
- "deploys" is a sidebar group; the deploy itself shows as a terminal pane (rejected: a list-style deploys panel)
- top bar holds the sidebar toggle, a device switcher pill and tabs
- activity is a sidebar mode grouped blocked, working, done (rejected: a popover, and a full page)
- working is shown by three dots; blocked by an orange label; done green; failed red
- no brand row or logo in the window sidebar (tried, rejected)
- settings is a separate window; resume is its first page
- extensions appear in the command palette and settings, not in the main window

## tokens

- window `#17181C`, sidebar `#1B1C21`, terminal `#0F1013`, selected row `#2B2D33`, pane border `#26282D`
- text `#ECEDEF`, secondary `#A4A7AE`, tertiary `#8A8E96`
- selection `#2F6FD6`, needs you `#FF7A59`, done `#6FCF97`, failed `#F2615A`
- ui font inter, terminal font jetbrains mono
- these become platform roles later, see [05-platforms.md](05-platforms.md)

## screens drawn

desktop:

- workspace (studio sidebar, tabs, agent pane, dev server pane, vercel pane)
- device switcher menu
- activity sidebar
- command palette
- settings, resume page

phone:

- activity
- studio
- terminal, with yes and no buttons for a permission request and a key row

supporting:

- style guide (color, type, status indicators, service icons)
- logo silhouettes
- logo shading

known stale: the device switcher and activity sidebar artboards predate the deploys group and the vercel pane. the service icons are placeholder marks, not official logos.

## logo

- a pterodactyl head, inspired by rex's dinosaur: one soft white form on a gradient tile, with a flat one-color version
- silhouette path taken, in order
  - baby proportions: large round head, short beak, stub crest
  - head on a short neck running off the bottom
  - a near wing shoulder leaving the left edge
  - a far wing: a thin tapered sliver from behind the neck, under the chin, thicker at the base, with three small fingers at its tip
- rejected along the way
  - line-art and bird-like heads ("reads as a bluejay")
  - tilted eyes; the eye is an upright oval
  - an upper beak overbite
  - a far wing sweeping right, a far wing rising on the left, a sharp pointed far wing
  - fingers on the near wing
- shading
  - one light from the top right
  - the white body turns translucent toward the bottom left so the background tints it
  - soft drop shadow, inner rim highlight and shade
  - mouth is a dark recess that fades from the corner outward (a flat dark wedge was rejected)
- gradient
  - "dawn" chosen: sky blue into lilac, peach at the bottom left
  - a fuller version adds separate color zones (aqua, blue, violet, pink, peach, yellow), closer to how rex's gradient is built
  - the choice between the simple and the full version is open
- open problems
  - the head fills the tile and needs to shrink
  - the far wing and its fingers are too faint and vanish at 32 px
  - the softened crest can read as a dolphin

## naming

candidates raised: dactyl, ptera, terry, dax.

- dactyl: recommended. says pterodactyl, also means finger, easy to say
- dax: shortest to type; common name already used by other products
- ptera: silent p, people will type "terra"
- terry: reads as a person's name
- possible split: dactyl as the product, `dax` as the short command
- not checked: whether `dactyl` or `dax` collide with existing package or binary names
