#!/usr/bin/env python3
"""Generate a second seamless piano-style loop (pure Python synth, no assets).

Writes assets/music/piano_loop_02.wav: a gentle Am–F–C–G arpeggio loop whose
last 0.5s crossfades into its first 0.5s so loop_sec repeats seamlessly.
Register it in config/music.json (see README) with its own min/max window.
"""
import math
import os
import struct
import wave

SR = 22050
DUR = 16.0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'music', 'piano_loop_02.wav')

# Am7 - Fmaj7 - Cmaj7 - G6, root + arpeggio notes (Hz)
CHORDS = [
    [220.00, 261.63, 329.63, 392.00],
    [174.61, 220.00, 261.63, 329.63],
    [196.00, 246.94, 293.66, 392.00],
    [130.81, 196.00, 246.94, 329.63],
]


def note(freq, t, decay=2.2):
    env = math.exp(-t * decay)
    return (math.sin(2 * math.pi * freq * t)
            + 0.4 * math.sin(2 * math.pi * freq * 2 * t)
            + 0.12 * math.sin(2 * math.pi * freq * 3 * t)) * env


def main():
    n = int(SR * DUR)
    buf = [0.0] * n
    step = DUR / 16.0  # 16 eighth-note slots, one chord per 4 slots
    for i in range(16):
        chord = CHORDS[(i // 4) % 4]
        start = int(i * step * SR)
        for j, freq in enumerate(chord):
            t0 = start + int(j * step * SR / 4)
            length = int(step * SR * 0.95)
            for k in range(length):
                idx = t0 + k
                if idx >= n:
                    break
                buf[idx] += 0.16 * note(freq, k / SR)
    # Seamless loop: crossfade the tail into the head.
    fade = int(SR * 0.5)
    for k in range(fade):
        a = k / fade
        buf[k] = buf[k] * a + buf[n - fade + k] * (1 - a)
    peak = max(1e-6, max(buf))
    gain = 0.85 / peak
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with wave.open(OUT, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = b''.join(struct.pack('<h', int(max(-1, min(1, s * gain)) * 32767)) for s in buf)
        w.writeframes(frames)
    print(f'wrote {OUT} ({DUR}s, {SR} Hz mono)')


if __name__ == '__main__':
    main()
