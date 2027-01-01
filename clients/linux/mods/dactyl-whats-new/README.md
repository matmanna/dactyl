# what's new

_the card after an update, and the view that shows what changed_

## add a change

- a pull request that changes what a person sees or presses adds it to `releases/next/notes.json`, in the same pull request
  - a line in `also`, or a highlight with a clip when it is one of the few things worth showing
  - when it changes something people already do (a key that is now taken, a link that opens somewhere else), give it a `setting`: the view then links to where it is turned off or set up
- `setting` is `{ "section", "row", "label" }` for a row of a settings section, or `{ "section": "keyboard", "find", "label" }` for a search in the shortcuts
  - `section` and `row` are the ids in `dactyl-settings`, and `label` is the row's title

```json
{
  "summary": "one sentence for the card",
  "picture": "card.webp",
  "highlights": [
    { "title": "short title", "text": "one or two sentences", "clip": "name.webp", "still": "name-still.webp", "seconds": 5.6,
      "alt": "what the clip shows, for people who cannot see it",
      "setting": { "section": "terminal", "row": "links_open", "label": "Links that open in a browser pane" } }
  ],
  "also": [
    "a smaller change in one sentence",
    { "text": "one with a setting", "setting": { "section": "keyboard", "find": "Move tab", "label": "Move tab" } }
  ]
}
```

## pictures

- `picture`: a still 640x360 for the card, cropped so it can be read at 300 px wide. without it the card shows the first highlight's still
- `clip`: animated webp, 960x540, 12 frames a second, 5 to 8 seconds, dark theme, zoom 1.5
- `still`: the clip's last frame. `seconds`: the clip's length; it plays twice and then rests on the still
- made-up data only: no real name, home folder, host or session in a picture
- `alt`: what the clip shows. the docs site needs it; the window does not read it
- the first highlight in `next` brings a `summary` and a `picture` called `card.webp` with it
- pictures of earlier versions can be deleted: earlier versions show as text here. once `next` has pictures, delete the last release's, as the size limit is for all of them. leave `clip`, `still` and `alt` in `notes.json`, because [the docs site](../../../../site/README.md#whats-new) keeps its own copy of the files
- `node clients/linux/tools/test-news.mjs` checks the files and that all of them together stay under 1.5 MB

from a recording:

```sh
ffmpeg -i take.mkv -vf "scale=960:540:flags=lanczos,fps=12" -c:v libwebp_anim -quality 72 -compression_level 6 -loop 0 name.webp
```

## at a release

- `git mv releases/next releases/<version>`, with the version from `VERSION`. no code changes
- write `summary`, and keep four highlights or so: move the rest to `also`
- `node site/tools/whats-new.mjs` puts the version on the docs site's what's new page. commit what it changes
- `tools/check.sh mods` fails while `VERSION` has no folder here, and so does the release workflow at the tag
- a release with fixes only has `also` and no highlights: its card has no picture

## when the card shows

- once per version, at the first window that starts with it
- not on a first install, not after it was dismissed or opened, not with settings > about > `Offer what's new after an update` off
- the newest version folder in `releases/` decides. `next` is not shown
