#!/usr/bin/env python3
"""The "upload" command: register given images/videos into config/media.json.

Usage (the agent runs this when the user says "upload ..."):
  python scripts/add_media.py upload <file-or-folder> [--kind image|video] [--tags a,b]
  python scripts/add_media.py upload --drive <drive_file_id> --name cover.jpg
  python scripts/add_media.py list

Files are copied into assets/media/images or assets/media/videos. Each entry
gets a stable id, the original name, size, and a 'light' preset (per-image light
effect; default 'neutral'). Edit media.json later to change light/timing.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_JSON = os.path.join(ROOT, 'config', 'media.json')
IMG = {'.jpg', '.jpeg', '.png', '.webp'}
VID = {'.mp4', '.mov', '.webm', '.m4v'}


def load():
    with open(MEDIA_JSON, encoding='utf-8') as f:
        return json.load(f)


def save(d):
    with open(MEDIA_JSON, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write('\n')


def kind_of(path, forced=None):
    if forced:
        return forced
    ext = os.path.splitext(path)[1].lower()
    if ext in IMG:
        return 'image'
    if ext in VID:
        return 'video'
    raise SystemExit(f'unsupported file type: {path}')


LIGHT_PRESETS = ['neutral', 'bright', 'warm', 'cool', 'contrast', 'moody', 'airy', 'golden']
MOTION_PRESETS = ['push-in', 'pull-out', 'drift', 'pan-up', 'push-in', 'drift']


def preset_for(h, kind):
    """Every photo gets its OWN light effect and camera move (golden rule:
    vary the treatment per shot, keep the subject in the safe frame)."""
    n = int(h[:4], 16)
    light = LIGHT_PRESETS[n % len(LIGHT_PRESETS)]
    motion = MOTION_PRESETS[(n // 3) % len(MOTION_PRESETS)] if kind == 'image' else 'still'
    return light, motion


def add_one(d, src, kind, tags, light=None, motion=None):
    ext = os.path.splitext(src)[1].lower()
    sub = 'images' if kind == 'image' else 'videos'
    h = hashlib.sha1(open(src, 'rb').read()).hexdigest()[:10]
    name = f'{h}{ext}'
    dst_dir = os.path.join(ROOT, 'assets', 'media', sub)
    os.makedirs(dst_dir, exist_ok=True)
    shutil.copy2(src, os.path.join(dst_dir, name))
    entry_id = os.path.splitext(name)[0]
    key = 'images' if kind == 'image' else 'videos'
    if any(e['id'] == entry_id for e in d[key]):
        return None
    auto_light, auto_motion = preset_for(h, kind)
    entry = {
        'id': entry_id,
        'file': f'assets/media/{sub}/{name}',
        'original_name': os.path.basename(src),
        'size_bytes': os.path.getsize(src),
        'light': light or auto_light,
        'motion': motion or auto_motion,
        'tags': tags,
        'text_safe_zone': 'center',
        'safe_note': 'Keep the subject out of the top/bottom IG UI bands; text sits centred in the safe frame.',
    }
    d['images' if kind == 'image' else 'videos'].append(entry)
    return entry


def cmd_upload(a):
    d = load()
    srcs = []
    if a.path:
        if os.path.isdir(a.path):
            for fn in sorted(os.listdir(a.path)):
                srcs.append(os.path.join(a.path, fn))
        else:
            srcs.append(a.path)
    if not srcs:
        raise SystemExit('nothing to upload')
    added = []
    for s in srcs:
        try:
            kind = kind_of(s, a.kind)
        except SystemExit:
            continue
        e = add_one(d, s, kind, [t for t in (a.tags or '').split(',') if t])
        if e:
            added.append(e['file'])
    save(d)
    print(json.dumps({'added': added, 'count': len(added)}, ensure_ascii=False))


def cmd_list(_a):
    d = load()
    print(json.dumps({'images': len(d['images']), 'videos': len(d['videos'])}))
    for k in ('images', 'videos'):
        for e in d[k]:
            print(f"{k[:-1]:6} {e['id']}  light={e.get('light')}  {e.get('original_name','')}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    u = sub.add_parser('upload')
    u.add_argument('path', nargs='?')
    u.add_argument('--kind', choices=['image', 'video'])
    u.add_argument('--tags')
    u.add_argument('--light', help='override the auto light preset for this upload')
    u.add_argument('--motion', help='override the auto camera move (photos)')
    u.add_argument('--drive', help='drive file id (download is done by the agent first)')
    u.add_argument('--name')
    sub.add_parser('list')
    a = ap.parse_args()
    if a.cmd == 'upload':
        cmd_upload(a)
    else:
        cmd_list(a)


if __name__ == '__main__':
    main()
