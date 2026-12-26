#!/usr/bin/env python3
"""Bulk-import a folder of photos/videos (e.g. PHOTO-SC) into the media lists.

Images are re-encoded to WebP (quality 82, long side <= 1920px, metadata
stripped) per the repo image rule, then registered with their own light
preset + camera move (see add_media.preset_for). Videos are copied as-is.

Usage:
  python scripts/import_photos.py ../../PHOTO-SC [--tags a,b]
  python scripts/import_photos.py list
"""
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from add_media import load, save, preset_for  # noqa: E402

IMG = {'.jpg', '.jpeg', '.png', '.webp'}
VID = {'.mp4', '.mov', '.webm', '.m4v'}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_SIDE = 1920
QUALITY = 82


def add_image(d, src, tags):
    from PIL import Image
    h = hashlib.sha1(open(src, 'rb').read()).hexdigest()[:10]
    key = 'images'
    if any(e['id'] == h for e in d[key]):
        return None
    dst_dir = os.path.join(ROOT, 'assets', 'media', 'images')
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, f'{h}.webp')
    with Image.open(src) as im:
        im = im.convert('RGB')
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        im.save(dst, 'WEBP', quality=QUALITY, method=6)
    light, motion = preset_for(h, 'image')
    entry = {
        'id': h, 'file': f'assets/media/images/{h}.webp',
        'original_name': os.path.basename(src), 'size_bytes': os.path.getsize(dst),
        'light': light, 'motion': motion, 'tags': tags,
        'text_safe_zone': 'center',
        'safe_note': 'Keep the subject out of the top/bottom IG UI bands; text sits centred in the safe frame.',
        'source': 'import_photos (WebP q82, <=1920px)',
    }
    d[key].append(entry)
    return entry


def add_video(d, src, tags):
    ext = os.path.splitext(src)[1].lower()
    h = hashlib.sha1(open(src, 'rb').read()).hexdigest()[:10]
    if any(e['id'] == h for e in d['videos']):
        return None
    dst_dir = os.path.join(ROOT, 'assets', 'media', 'videos')
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, f'{h}{ext}')
    shutil.copy2(src, dst)
    light, motion = preset_for(h, 'video')
    entry = {
        'id': h, 'file': f'assets/media/videos/{h}{ext}',
        'original_name': os.path.basename(src), 'size_bytes': os.path.getsize(src),
        'light': 'neutral', 'motion': 'still', 'tags': tags,
        'text_safe_zone': 'center',
    }
    d['videos'].append(entry)
    return entry


def main():
    if len(sys.argv) < 2 or sys.argv[1] == 'list':
        d = load()
        print(json.dumps({'images': len(d['images']), 'videos': len(d['videos'])}))
        return 0
    folder = sys.argv[1]
    tags = []
    if '--tags' in sys.argv:
        tags = [t for t in sys.argv[sys.argv.index('--tags') + 1].split(',') if t]
    d = load()
    added = []
    for fn in sorted(os.listdir(folder)):
        src = os.path.join(folder, fn)
        if not os.path.isfile(src):
            continue
        ext = os.path.splitext(fn)[1].lower()
        e = None
        if ext in IMG:
            e = add_image(d, src, tags)
        elif ext in VID:
            e = add_video(d, src, tags)
        if e:
            added.append(e['file'])
    save(d)
    print(json.dumps({'added': len(added), 'images': len(d['images']), 'videos': len(d['videos'])}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
