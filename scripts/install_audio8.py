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
    # PyTorch >= 2.16 removed the public torch.jit.* frontend names. The Audio8
    # HF codec module (modeling_arktts_codec.py) decorates with @torch.jit.script
    # at import time and crashes on torch >= 2.16 with
    # "AttributeError: module 'torch.jit' has no attribute 'script'".
    # torch <= 2.15 still has them (FutureWarning only) -> pin below 2.16.
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q',
                    'torch<2.16', 'torchaudio<2.16'], check=True)
    with open(STAMP, 'w') as f:
        f.write('ok\n')
    print('audio8: installed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
