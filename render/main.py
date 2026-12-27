#!/usr/bin/env python3
"""CLI for RenderingReel.

Examples:
  python render/main.py --media assets/media/images/sunset.jpg --text "سلام" --mode reel
  python render/main.py --media <url> --text "..." --mode story --caption
  python render/main.py --mode reel --text "..." --vocal          # vocal OFF unless --vocal
  python render/main.py --job jobs/example.json --out out/x.mp4

Story mode never uses a vocal, even if --vocal is passed.
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from renderer import render  # noqa: E402


def load_json(p):
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


def pick_music(cfg, mode, job=None):
    """Reels and stories choose music independently (shared track list).

    Mode settings live in cfg['reel'] / cfg['story']:
    music_mode 'random' (any enabled track) or 'single' (fixed track).
    A job may override with music_mode / music_id.
    """
    tracks = [t for t in cfg.get('music', []) if t.get('enabled', True)]
    if not tracks:
        return None
    conf = cfg.get(mode, {})
    sel = (job or {}).get('music_mode') or conf.get('music_mode', 'random')
    if sel == 'single':
        pid = (job or {}).get('music_id') or conf.get('single_music_id')
        return next((t for t in tracks if t['id'] == pid), tracks[0])
    return random.choice(tracks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default=os.path.join(ROOT, 'config', 'settings.json'))
    ap.add_argument('--media')
    ap.add_argument('--text', default='')
    ap.add_argument('--mode', choices=['reel', 'story'], default='reel')
    ap.add_argument('--ratio', choices=['9:16', '4:5', '1:1', '16:9'])
    ap.add_argument('--brand')
    ap.add_argument('--caption', action='store_true', help='source had a caption: 50%% dark overlay')
    ap.add_argument('--vocal', action='store_true', help='reels only; OFF by default')
    ap.add_argument('--light')
    ap.add_argument('--motion', help='still|push-in|pull-out|drift|pan-up (photos only)')
    ap.add_argument('--job')
    ap.add_argument('--out', default='out/render.mp4')
    ap.add_argument('--fonts', default=os.path.join(ROOT, 'assets', 'fonts'))
    a = ap.parse_args()

    cfg = load_json(a.config)
    # The track list lives in config/music.json next to settings.json.
    music_path = os.path.join(os.path.dirname(os.path.abspath(a.config)), 'music.json')
    if os.path.exists(music_path):
        cfg['music'] = load_json(music_path).get('music', cfg.get('music', []))
    if 'music' not in cfg:
        cfg['music'] = []
    job = load_json(a.job) if a.job else {}

    media = job.get('media') or a.media
    text = job.get('text', a.text)
    mode = job.get('mode', a.mode)
    if not media and mode != 'story':
        ap.error('--media or job.media is required (story uses the configured background)')
    ratio = job.get('ratio') or a.ratio or cfg['render']['default_ratio']
    brand = a.brand if a.brand is not None else job.get('brand', cfg['brand']['text'])
    caption_mode = bool(job.get('caption_mode', a.caption))
    # Vocal: default OFF; reels only; only when the job (or --vocal) asks for
    # it, which the Shift worker only does when voice mode is on. Never stories.
    vocal = bool(job.get('vocal', a.vocal)) and mode == 'reel'
    light = job.get('light') or a.light
    motion = job.get('motion') or a.motion

    music = job.get('music') or pick_music(cfg, mode, job)
    music_path = None
    music_meta = {}
    if music:
        music_meta = music if isinstance(music, dict) else next(
            (t for t in cfg['music'] if t['id'] == music), {})
        music_file = music_meta.get('file', '')
        # Direct http(s) URLs (added from the site's music catalog) go straight
        # to ffmpeg; repo-relative paths resolve against the checkout root.
        music_path = music_file if music_file.startswith(('http://', 'https://')) else os.path.join(ROOT, music_file)

    if mode == 'story':
        # Story: fixed bg video + story text; loop length = music loop.
        story_bg = cfg['story']['background_video']
        media = job.get('media') or a.media or story_bg
        ratio = '9:16'

    opts = {
        'media': media,
        'text': text,
        'mode': mode,
        'ratio': ratio,
        'brand': brand,
        'caption_mode': caption_mode,
        'vocal': vocal,
        'voice_text': job.get('voice_text', text if vocal else ''),
        'vocal_config': cfg['vocal'].get('settings', {}),
        'light': light,
        'motion': motion,
        'out': a.out,
        'fonts_dir': a.fonts,
        'music': music_path,
        'music_loop_sec': music_meta.get('loop_sec'),
        'music_min_sec': music_meta.get('min_sec'),
        'music_max_sec': music_meta.get('max_sec'),
        'per_part_sec': cfg['text']['per_part_sec'],
        'brand_font': cfg['brand']['font_id'],
        'brand_size': cfg['brand'].get('size'),
        'font_id': cfg['text']['font_id'],
        'font_weight': cfg['text']['font_weight'],
        'text_color': cfg['text']['color'],
        'shadow': True,
    }
    if mode == 'reel' and not text:
        opts['music_min_sec'] = None  # plain media reel follows song length
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    out = render(opts)
    print(json.dumps({'output': out, 'mode': mode, 'vocal': vocal, 'ratio': ratio}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
