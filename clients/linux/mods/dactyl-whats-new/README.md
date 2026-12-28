# what's new

_the card after an update, and the view that shows what changed_

## add a release

- make `releases/<version>/notes.json`, with the version from `VERSION`. no code changes

```json
{
  "summary": "one sentence for the card",
  "picture": "card.webp",
  "highlights": [
    { "title": "short title", "text": "one or two sentences", "clip": "name.webp", "still": "name-still.webp", "seconds": 5.6 }
  ],
  "also": ["a smaller change in one sentence"]
}
```

- `picture`: a still 640x360 for the card, cropped so it can be read at 300 px wide. without it the card shows the first highlight's still
- four highlights or so
- `clip`: animated webp, 960x540, 12 frames a second, 5 to 8 seconds, dark theme, zoom 1.5
- `still`: the clip's last frame. `seconds`: the clip's length; it plays twice and then rests on the still
- made-up data only: no real name, home folder, host or session in a picture
- pictures of earlier versions can be deleted, and `clip` and `still` with them: earlier versions show as text
- `node clients/linux/tools/test-news.mjs` checks the files and that all of them together stay under 1.5 MB

from a recording:

```sh
ffmpeg -i take.mkv -vf "scale=960:540:flags=lanczos,fps=12" -c:v libwebp_anim -quality 72 -compression_level 6 -loop 0 name.webp
```

## when the card shows

- once per version, at the first window that starts with it
- not on a first install, not after it was dismissed or opened, not with settings > about > `Offer what's new after an update` off
- the newest folder in `releases/` decides, so an update without notes offers nothing new
