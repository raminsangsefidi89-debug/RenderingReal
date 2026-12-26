# Agent instructions — RenderingReel

## Commands

### `upload` — add images/videos to the media list
When the user says **"upload"** (followed by files or a Drive folder/file), do this:

1. Get the files into the workspace (Drive: download via the Drive connector by file ID; folder `1G-NB2d2yj0T9HiQNtGUsUSBEmxHDov4l`. Repo folders like `PHOTO-SC/` are already local).
2. Run `python scripts/add_media.py upload <path-or-folder> [--kind image|video] [--tags ...] [--light ...] [--motion ...]`.
   For a whole photo folder, prefer `python scripts/import_photos.py <folder> --tags ...` (WebP q82, ≤1920px).
3. Run `python scripts/add_media.py list` and report the counts.
4. Commit and push `assets/media/` and `config/media.json` to the current branch.

Never edit `config/media.json` by hand for new media. Every entry gets its
own `light` preset and (for photos) its own `motion` camera move automatically.

### `render` — make a reel or story
`python render/main.py --job job.json --out out/reel.mp4`
- Vocal is OFF by default. Only add `--vocal` for reels, and only when voice mode is on. Never add it for stories.

### `merge` — merge a delivered zip into this repo
When the user gives a RenderingReel zip and says "merge": extract it, copy files over
this repo without deleting unrelated files, keep `config/media.json` and `config/music.json`
lists (merge entries, do not duplicate), run `python scripts/install_audio8.py`, then commit.

## Rules
- Brand default is `DOKHTAARI` — **no `@` sign** — bottom-left, italic, small, inside the safe frame. It is set in `config/settings.json` (`brand.text`).
- Default text font is **Doran ExtraBold** (`text.font_id: doran`, weight 800).
- Stories: background = Drive video `1s-Q4iaDSNzLMPrddwPYtGmP7bWZmEesf` (shipped as `assets/media/videos/story_bg_…mp4`), unless the story message carries its own media. No brand, no vocal. 4 stories/day by default; the rest wait in the Shift queue for tomorrow.
- Group rules: media+caption → 50% dark overlay + text (reels also get the brand); media alone → as-is.
- Zernio publish runs immediately (`publishNow: true`, no confirmation, no dry-run).
- Keep the English label "Reel Maker" as is. Do not translate it.
