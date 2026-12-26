# RenderingReal

# RenderingReel

HD (1080p) Instagram **Reel** and **Story** renderer. Input: a Persian/Arabic text
(one Telegram group message = one reel) plus an image or video. Output: MP4 with
text, soft shadow, optional 50% dark overlay, brand watermark, looped music, and an
optional Audio8 Persian vocal (OFF by default).

## Layout

| Path | What |
|---|---|
| `render/renderer.py` | ffmpeg + overlay compositor (loop, ratio crop, camera motion, 5s text parts, brand, music) |
| `render/text_layout.py` | HarfBuzz/FreeType Persian shaping, emoji, paragraph-aware wrap & split |
| `render/main.py` | CLI entry (`--media --text --mode --ratio --caption --vocal --motion --job`) |
| `render/audio8.py` | Audio8-Persian-TTS wrapper (vocal, reels only, only when enabled) |
| `config/settings.json` | Brand, text (Doran ExtraBold), vocal, reel/story music modes, Drive IDs, Zernio settings |
| `config/media.json` | **List of images and videos** the renderer may use, each with its own `light` + `motion` |
| `config/music.json` | **List of music tracks** (min/max/loop seconds per track) |
| `assets/fonts/` | Bundled fonts: **Doran** (default, ExtraBold), Estedad, Vazirmatn, IRANSansX + Noto Color Emoji (in the zip) |
| `assets/media/` | Image and video files (added by `scripts/add_media.py` / `scripts/import_photos.py`) |
| `assets/music/` | Music loops (`piano_loop_01.wav`, `piano_loop_02.wav` — generated, seamless) |
| `vendor/Audio8-Persian-TTS` | Downloaded by `scripts/fetch_audio8.sh` (shipped in the zip) |
| `.github/workflows/render-reel.yml` | Renders a job and attaches MP4 + `cover.jpg` (first frame) to a GitHub Release |

## Rules implemented

- **Media only (no caption)** → posted as-is.
- **Media + caption** → 50% dark overlay + text.
- **Reel** → brand watermark bottom-left (italic, small, inside the safe frame). Default **`DOKHTAARI`** (no `@`), changeable in `config/settings.json` (`brand.text`) or per job (`brand`).
- **Text font** → **Doran ExtraBold** by default (`text.font_id: doran`, weight 800). Size is slightly small on purpose: 4.0% of frame height, auto-shrinking until long parts fit.
- **Stories** → background video from Drive (`story.background_drive_id`, also shipped as `assets/media/videos/story_bg_…mp4`), text placed centred in the safe zone, no brand, no vocal. If the story message carries its own media, that media is used instead.
- **Long text** → split at paragraph boundaries (never mid-word), 5 seconds per part. Per-part time is `text.per_part_sec` (default 5) and can be changed per image/job.
- **Loop** → every output loops (video and music loop seamlessly; music is snapped to whole loop lengths). Music loop length is set in `config/music.json`.
- **Music duration** → normal reels follow the song length. Multi-part reels obey each track's `min_sec` / `max_sec`. Reels and stories pick music independently (`reel.music_mode` / `story.music_mode`: `random` or `single` + `single_music_id`); the track list is shared.
- **Shorter ratios** → `9:16` (reel), `4:5` (shorter), `1:1`, `16:9` (cinematic). Set in `render.default_ratio` or per job.
- **Light effect** → each media entry has its **own** `light` preset (`neutral`, `bright`, `warm`, `cool`, `contrast`, `moody`, `airy`, `golden`) — assigned automatically at upload, never the same for every photo.
- **Camera motion** → each **photo** entry has its own `motion` preset (`still`, `push-in`, `pull-out`, `drift`, `pan-up`): a slow Ken Burns move with short loop fades, so photos feel alive instead of frozen. Videos already move; `motion` is ignored for them.
- **Golden rules of photography** → keep the subject out of the top/bottom Instagram UI bands (safe frame), text centred in the safe zone, one consistent crop per ratio, and vary light/motion per shot instead of one blanket treatment. If a photo is too tight for white text, the renderer already adds the soft scrim (or the 50% overlay with a caption) — do not darken the photo itself.
- **Vocal** → OFF by default. Enable with `--vocal` (**reels only, never stories**), and only when voice mode is on. Music is ducked under the vocal. A reel without voice mode stays music-only.
- **Emotion tags** such as `[خندیدن]` are kept in `voice_text` and passed through to Audio8 unchanged.

## How the agent adds images and videos to the lists

The lists are `config/media.json` (`images`, `videos`). Never edit them by hand.
Use the upload command — this is also the **"upload"** command an agent runs
whenever the owner says *upload* with files or a Drive folder:

1. Get the files into the workspace. Either they are already in the repo
   (e.g. `PHOTO-SC/`), or they are Drive files: download each one first
   (the agent uses the Drive connector and the file ID; the source folder is
   `1G-NB2d2yj0T9HiQNtGUsUSBEmxHDov4l`, file list in `config/drive-source.json`).
2. Run the upload command:
   ```bash
   python scripts/add_media.py upload path/to/file.jpg --kind image --tags sunset
   python scripts/add_media.py upload path/to/folder            # every file inside
   python scripts/add_media.py upload clip.mp4 --kind video
   python scripts/add_media.py list                              # check counts
   ```
   For a whole photography folder (re-encoded to WebP q82, ≤1920px, per the
   repo image rule, videos copied as-is):
   ```bash
   python scripts/import_photos.py ../../PHOTO-SC --tags photo-sc
   ```
3. The script copies the file to `assets/media/images` or `assets/media/videos`
   (renamed by content hash, so duplicates are skipped) and adds an entry with
   its **own** `light` and `motion` presets (deterministic per file) and
   `text_safe_zone: "center"`. Override for one upload with `--light` / `--motion`;
   afterwards, edit that entry's `light` / `motion` fields in `media.json`.
4. Commit the new files and `config/media.json`, then push.

Entries can also be removed: delete the object from the list and its file
(or use the delete button on the site's Video Gen page, which commits the
same change through the GitHub API). If a photo needs to be wider/taller for
a ratio, re-crop it **without changing its content** (centre-crop to the
safe frame) instead of stretching; text legibility comes from the scrim /
50% overlay, not from altering the photo.

## Adding music

Add a `.wav`/`.mp3` loop to `assets/music/` and append an object to `config/music.json`:
`id`, `file`, `loop_sec`, `min_sec`, `max_sec`, `enabled`. `min_sec`/`max_sec` bound
multi-part reel lengths; normal reels follow `loop_sec` multiples.
Music-mode settings are separate per type in `config/settings.json`:
`reel.music_mode` and `story.music_mode` (`random` or `single`, plus `single_music_id`).

Two seamless piano loops ship in the zip, both generated in-repo (no external
samples, nothing to license):

- `piano_loop_01.wav` — original synth loop (keep as the reliable default).
- `piano_loop_02.wav` — Am–F–C–G arpeggio, generated by `scripts/gen_piano_loop.py`
  (rerun it any time to regenerate; its tail crossfades into its head).

No external loop-music repo is bundled: the generated loops are license-clean
and loop exactly. If you later want recorded piano loops, drop licensed
`.wav` files into `assets/music/` and register them the same way.

## Render locally

```bash
pip install -r requirements.txt
python render/main.py --media assets/media/images/<id>.webp --text "متن" --mode reel
python render/main.py --media assets/media/images/<id>.webp --text "متن" --mode reel --vocal
python render/main.py --media assets/media/videos/<id>.mp4 --text "متن" --mode story --caption
```

Requires `ffmpeg` on PATH.

## Telegram group rules (implemented by the site bot + Shift worker)

- Media alone in the **story** group → story as-is; media + caption in the story group → 50% dark overlay + text, as a story.
- Media alone in the **reel** group → reel as-is; media + caption in the reel group → 50% dark overlay + text + brand bottom-left, as a reel.
- The caption sent to Instagram is the original text run through the Workers AI SEO caption writer (brand at the end, ≤5 hashtags); when voice mode is on it also returns `voice_text` for the vocal.
- The group reaction still applies; on success the bot sends only the published Instagram link (with the cover = first frame), not the video file.

## Audio8 install

```bash
bash scripts/fetch_audio8.sh      # downloads ard9/Audio8-Persian-TTS into vendor/
python scripts/install_audio8.py  # auto-install requirements (idempotent)
```

The release zip already contains `vendor/` so the step is optional there.
The standalone voice worker lives in the sibling repo **RenderingVoic**
(`raminsangsefidi89-debug/RenderingVoic`) — same model, its own zip/prompt.

## GitHub Action

`Render Reel` (`workflow_dispatch`) takes a base64 job JSON and a release tag. It renders the
MP4 plus `cover.jpg` (first frame) and attaches both to that release. Zernio publish then
fetches the release asset URL with the same token and publishes immediately
(`publishNow: true`, no confirmation).

## License — proprietary, owner only

This repository is **proprietary**. It is **not open source** and it is not
published under MIT/Apache/GPL or any other open-source license.

Copyright (c) 2025-2026 **raminsangsefidi89-debug** — All Rights Reserved.

Nobody except the owner (and people the owner has authorised **in writing**)
may copy, clone, download, fork, run, use, modify, distribute, or publish this
code, its media library, its fonts, its prompts, or its outputs. Public
visibility on GitHub grants **no** rights. See [`LICENSE`](LICENSE) for the full
terms (including enforcement and termination).

Third-party parts keep their own licenses: `vendor/Audio8-Persian-TTS` is
Apache-2.0 (see its own `LICENSE` / `NOTICE`), and the bundled fonts remain under
their own font licenses.

> **فارسی:** این مخزن اختصاصی است و هیچ لایسنس اوپن‌سورسی ندارد. کپی، دانلود،
> فورک، اجرا، استفاده، تغییر یا انتشار آن — کد، مدیا، فونت، پرامپت و خروجی —
> بدون اجازه کتبی مالک ممنوع است. مشاهده عمومی مخزن هیچ حقی ایجاد نمی‌کند.
> متن کامل: [`LICENSE`](LICENSE)
