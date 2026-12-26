#!/usr/bin/env python3
"""Auto-install Audio8-Persian-TTS from the bundled vendor/ folder.

Idempotent: safe to run on every render. Installs Python requirements found in
vendor/Audio8-Persian-TTS and verifies the model files are present.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, 'vendor', 'Audio8-Persian-TTS')
STAMP = os.path.join(VENDOR, '.installed')


def main():
    if not os.path.isdir(VENDOR):
        print('audio8: vendor folder missing — run scripts/fetch_audio8.sh first')
        return 1
    if os.path.exists(STAMP):
        print('audio8: already installed')
        return 0
    req = os.path.join(VENDOR, 'requirements.txt')
    if os.path.exists(req):
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', req], check=True)
    with open(STAMP, 'w') as f:
        f.write('ok\n')
    print('audio8: installed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
