#!/usr/bin/env python3
"""Audio8-Persian-TTS vocal wrapper (github.com/ard9/Audio8-Persian-TTS).

Calls the upstream CLI that ships in vendor/Audio8-Persian-TTS:

    python scripts/synthesize.py --model ArminRahimi/Audio8-TTS-Persian \
        --text "..." --output out.wav [--reference-audio REF --reference-text "..."] \
        [--temperature 0.8] [--seed 1234] [--lang fa]

Long text is split at paragraph boundaries (never mid-word), each chunk is
synthesized on its own and the wav pieces are concatenated, so a whole long
reel script is supported. Emotion tags such as [خندیدن] are passed through
in the text unchanged (the AI caption worker keeps them in voice_text).

Vocal is OFF by default and only used for reels when explicitly enabled.
Stories never get a vocal.
"""
import os
import subprocess
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VENDOR = os.path.join(ROOT, 'vendor', 'Audio8-Persian-TTS')
CLI = os.path.join(VENDOR, 'scripts', 'synthesize.py')
DEFAULT_MODEL = 'ArminRahimi/Audio8-TTS-Persian'
CHUNK_CHARS = 1200


def _paragraph_chunks(text, limit=CHUNK_CHARS):
    """Split on paragraph/ sentence boundaries; never cut a word in half."""
    paras = [p.strip() for p in str(text or '').split('\n') if p.strip()]
    chunks, cur = [], ''
    for para in paras:
        if not cur:
            cur = para
        elif len(cur) + 1 + len(para) <= limit:
            cur += '\n' + para
        else:
            chunks.append(cur)
            cur = para
        while len(cur) > limit:  # single huge paragraph: split at spaces
            cut = cur.rfind(' ', 0, limit)
            if cut <= 0:
                cut = limit
            chunks.append(cur[:cut].strip())
            cur = cur[cut:].strip()
    if cur:
        chunks.append(cur)
    return chunks or [str(text or '').strip()]


def _concat_wavs(paths, out):
    """Concatenate same-format wav files (upstream writes one sample rate)."""
    params, frames = None, []
    for p in paths:
        with wave.open(p, 'rb') as w:
            if params is None:
                params = w.getparams()
            frames.append(w.readframes(w.getnframes()))
    with wave.open(out, 'wb') as w:
        w.setparams(params)
        for f in frames:
            w.writeframes(f)
    return out


def _synth_chunk(text, out, cfg):
    cmd = [sys.executable, CLI,
           '--model', str(cfg.get('model') or DEFAULT_MODEL),
           '--text', text, '--output', out,
           '--lang', str(cfg.get('language') or 'fa')]
    if cfg.get('reference_audio'):
        cmd += ['--reference-audio', str(cfg['reference_audio'])]
    if cfg.get('reference_text'):
        cmd += ['--reference-text', str(cfg['reference_text'])]
    for key in ('temperature', 'seed'):
        if cfg.get(key) is not None:
            cmd += [f'--{key}', str(cfg[key])]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out


def synth_vocal(text, opts, tmp):
    """Return a wav path with the spoken Persian text, or None on failure."""
    if not os.path.exists(CLI):
        return None
    cfg = opts.get('vocal_config') or {}
    out = os.path.join(tmp, 'vocal.wav')
    try:
        chunks = _paragraph_chunks(text)
        if len(chunks) == 1:
            return _synth_chunk(chunks[0], out, cfg)
        pieces = []
        for i, chunk in enumerate(chunks):
            pieces.append(_synth_chunk(chunk, os.path.join(tmp, f'vocal_{i}.wav'), cfg))
        return _concat_wavs(pieces, out)
    except Exception:
        return None
