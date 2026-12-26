#!/usr/bin/env python3
"""Publish a rendered reel/story to Instagram via Zernio — FREE, no confirmation.

Publishing is allowed to run immediately (owner's instruction: «آزاد بدون
تأیید بره»): the payload always sends `publishNow: true` and never a dry run.

Env: ZERNIO_API_KEY, ZERNIO_ACCOUNT_ID (the single selected IG page).
Input: --video-url <public release-asset URL> --kind reel|story --caption ...
Output: JSON with the Zernio post id.
"""
import argparse
import json
import os
import sys
import urllib.request

BASE = os.environ.get('ZERNIO_BASE_URL', 'https://api.zernio.com')


def post_json(path, payload, key):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(),
                                 headers={'Authorization': f'Bearer {key}',
                                          'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video')
    ap.add_argument('--kind', choices=['reel', 'story'], default='reel')
    ap.add_argument('--caption', default='')
    ap.add_argument('--cover', default='', help='optional cover image URL')
    ap.add_argument('--video-url', required=True, help='public URL of the release asset')
    ap.add_argument('--dry-run', action='store_true', help='kept for compatibility; publishing is free by default')
    a = ap.parse_args()
    key = os.environ.get('ZERNIO_API_KEY')
    account = os.environ.get('ZERNIO_ACCOUNT_ID')
    if not key:
        print('missing ZERNIO_API_KEY', file=sys.stderr)
        return 2
    if not account:
        print('missing ZERNIO_ACCOUNT_ID (select one IG page in the Shift tab)', file=sys.stderr)
        return 2
    platform_options = {}
    if a.kind == 'reel':
        platform_options['shareToFeed'] = True
    else:
        platform_options['contentType'] = 'story'
    media_item = {'type': 'video', 'url': a.video_url}
    if a.cover:
        media_item['posterUrl'] = a.cover
    payload = {
        'content': a.caption,
        'mediaItems': [media_item],
        'platforms': [{'platform': 'instagram', 'accountId': account,
                       'platformOptions': platform_options}],
        'publishNow': True,
    }
    res = post_json('/v2/posts', payload, key)
    post = res.get('post') or res.get('data') or res
    print(json.dumps({'ok': True, 'postId': post.get('id'), 'raw': post}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
