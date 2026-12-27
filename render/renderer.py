#!/usr/bin/env python3
"""RenderingReel core renderer.

Builds Instagram Reel / Story videos from an image OR video source plus a
Persian/Arabic text (one text = one reel). Composes:

  * a soft, clean shadow/legibility scrim behind the text (or a 50% dark
    overlay when the source was sent *with a caption* in the group),
  * the text itself, paragraph-aware wrapped, split into 5s parts so long
    messages never break mid-word,
  * an italic, small brand watermark bottom-left inside the IG safe frame,
  * a per-clip music loop (seamless) at optional reduced volume when a vocal
    track is present,
  * optional Audio8 Persian TTS vocal (OFF by default; enable with --vocal).

Text is drawn once per part onto a transparent full-frame PNG and composited
over the (looped, ratio-cropped) source video with ffmpeg, so no per-frame
Python work is needed.

Aspect ratios: 9:16 (default reel), 4:5 (shorter), 1:1, 16:9 (cinematic).
"""
import json
import math
import os
import subprocess
import tempfile

from text_layout import (
    TextPainter, resolve_font, split_into_parts, split_paragraphs,
    wrap_paragraph,
)

# (width, height, label) — height "shorter" than the 9:16 reel per the brief.
SIZE_PRESETS = {
    '9:16': (1080, 1920, 'reel'),
    '4:5':  (1080, 1350, 'shorter'),
    '1:1':  (1080, 1080, 'square'),
    '16:9': (1920, 1080, 'cinematic'),
}

SAFE_MARGIN = 0.07          # fraction of frame kept clear (IG safe zone)
PER_PART_SEC = 5.0          # default seconds per text part
PART_CHARS = 180            # ~chars per part before paragraph split

LIGHT_PRESETS = {
    'neutral': '',
    'bright': 'eq=brightness=0.06:saturation=1.08',
    'warm':    'eq=brightness=0.03:saturation=1.12:temperature=0.06',
    'cool':    'eq=brightness=0.0:saturation=1.05:temperature=-0.06',
    'contrast':'eq=contrast=1.12:brightness=0.02',
    'moody':   'eq=brightness=-0.05:saturation=0.92:gamma=1.05',
    'airy':    'eq=brightness=0.08:saturation=1.04',
    'golden':  'eq=brightness=0.04:saturation=1.1:temperature=0.05',
}

DEFAULT_FONT = 'doran'          # Doran ExtraBold is the default reel font
DEFAULT_WEIGHT = 800

# Slow Ken Burns camera moves that bring still photos to life. Each media
# entry carries its own preset ('motion'), so no two clips move the same way.
MOTION_PRESETS = ('still', 'push-in', 'pull-out', 'drift', 'pan-up')
ZOOM_PER_SEC = 0.045            # gentle zoom rate (fraction of frame / sec)


def motion_filter(preset, width, height, total_sec, light=''):
    """ffmpeg video filter for a still image: 2x-pre-scaled zoompan move."""
    frames = max(1, int(round(total_sec * 30)))
    pre = (f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
           f"crop={width * 2}:{height * 2}")
    ctr_x = "iw/2-(iw/zoom/2)"
    ctr_y = "ih/2-(ih/zoom/2)"
    if preset == 'push-in':
        z = f"1+{ZOOM_PER_SEC:.3f}*on/30"
        x, y = ctr_x, ctr_y
    elif preset == 'pull-out':
        z = f"max(1,{1 + ZOOM_PER_SEC * total_sec:.3f}-{ZOOM_PER_SEC:.3f}*on/30)"
        x, y = ctr_x, ctr_y
    elif preset == 'drift':
        z = "1.18"
        x, y = "(iw-iw/zoom)*on/out", ctr_y
    elif preset == 'pan-up':
        z = "1.18"
        x, y = ctr_x, "(ih-ih/zoom)*(1-on/out)"
    else:  # still: no camera move — but still at the canvas size. (The 2x
        # pre-scale above exists only for zoompan; returning it directly made
        # still-photo reels 2160x3840 with the overlay shrunk into the
        # top-left quadrant.)
        still = (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                 f"crop={width}:{height}")
        return still + (f",{light}" if light else '')
    vf = pre + f",zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps=30"
    if light:
        vf += f",{light}"
    # Short fades make the loop point seamless instead of a hard jump.
    start_out = max(0.0, total_sec - 0.35)
    vf += f",fade=t=in:st=0:d=0.35,fade=t=out:st={start_out:.2f}:d=0.35"
    return vf


def light_filter(preset):
    if not preset:
        return ''
    return LIGHT_PRESETS.get(preset, LIGHT_PRESETS.get('neutral', ''))


def _shear_x(img, factor):
    """Apply an x-shear (italic) to an RGBA layer."""
    from PIL import Image
    w, h = img.size
    pad = int(abs(factor) * h) + 4
    canvas = Image.new('RGBA', (w + pad * 2, h), (0, 0, 0, 0))
    canvas.paste(img, (pad, 0), img)
    # x' = x + factor*y  ->  affine (1, factor, -pad,  0, 1, 0)
    return canvas.transform(
        canvas.size, Image.AFFINE, (1, factor, -pad, 0, 1, 0),
        resample=Image.BICUBIC, fillcolor=(0, 0, 0, 0))


def build_overlay(part_text, width, height, opts):
    """Return an RGBA PIL.Image (width x height) with scrim + text + brand."""
    from PIL import Image, ImageDraw, ImageFont
    fonts_dir = opts['fonts_dir']
    font_id = opts.get('font_id', DEFAULT_FONT)
    weight = int(opts.get('font_weight', DEFAULT_WEIGHT))
    text_rgb = _rgb(opts.get('text_color', '#ffffff'))
    brand = (opts.get('brand') or '').strip()
    brand_rgb = _rgb(opts.get('brand_color', '#ffffff'))
    caption_mode = bool(opts.get('caption_mode'))
    scrim = float(opts.get('scrim', 0.35 if not caption_mode else 0.5))
    shadow = opts.get('shadow', True)

    img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, 'RGBA')

    # 1) Legibility layer ------------------------------------------------
    if caption_mode:
        # 50% dark overlay over the whole frame (source sent with caption).
        draw.rectangle([0, 0, width, height], fill=(0, 0, 0, 128))
    else:
        # Soft bottom-to-top gradient scrim — very soft, clean.
        top = int(height * (1 - 2 * SAFE_MARGIN))
        for y in range(top, height):
            a = int(scrim * 255 * ((y - top) / max(1, height - top)) ** 1.4)
            draw.line([(0, y), (width, y)], fill=(0, 0, 0, a))
        # subtle top scrim for symmetry
        for y in range(0, int(height * SAFE_MARGIN)):
            a = int(scrim * 90 * (1 - y / max(1, height * SAFE_MARGIN)))
            draw.line([(0, y), (width, y)], fill=(0, 0, 0, a))

    # 2) Text ------------------------------------------------------------
    if part_text and part_text.strip():
        # Owner asked for slightly smaller text than the first draft: the
        # base size is 4.0% of frame height (was 5.2%), and long parts step
        # down automatically so they always fit the safe frame in <= max_lines.
        base_size = int(opts.get('font_size') or max(36, int(height * 0.040)))
        path = resolve_font(fonts_dir, font_id, weight)
        max_w = int(width * (1 - 2 * SAFE_MARGIN))
        max_lines = int(opts.get('max_lines', 6))
        paras = split_paragraphs(part_text)
        size, painter, lines = base_size, None, []
        for factor in (1.0, 0.88, 0.76, 0.64, 0.52):
            size = max(24, int(base_size * factor))
            painter = TextPainter(path, size, fonts_dir)
            lines = []
            for p in paras:
                lines.extend(wrap_paragraph(painter, p, max_w, max_lines - len(lines) + 1))
                if len(lines) >= max_lines:
                    break
            if len(lines) <= max_lines:
                break
        lines = lines[:max_lines]
        lh = int(size * 1.45)
        block_h = lh * len(lines)
        cy = int(height * float(opts.get('pos_y', 0.5)))
        y0 = cy - block_h // 2
        painter_layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        for i, line in enumerate(lines):
            ly = y0 + i * lh + size  # baseline approx
            # Center horizontally using measured width (HarfBuzz gives true RTL width)
            line_w = painter.measure(line)
            x = int((width - line_w) / 2)
            painter.draw_line(painter_layer, line, x, ly, text_rgb, shadow=shadow)
        img = Image.alpha_composite(img, painter_layer)

    # 3) Brand watermark (italic, small, bottom-left, inside safe frame) --
    if brand:
        bsize = int(opts.get('brand_size') or max(20, int(height * 0.016)))
        bpath = resolve_font(fonts_dir, opts.get('brand_font', 'iransansx'),
                             int(opts.get('brand_weight', 400)))
        bpainter = TextPainter(bpath, bsize, fonts_dir)
        bw = bpainter.measure(brand)
        mx = int(width * SAFE_MARGIN)
        my = int(height * (1 - SAFE_MARGIN)) - bsize
        brand_layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        bpainter.draw_line(brand_layer, brand, mx, my + bsize, brand_rgb, shadow=True)
        # Shear a strip around the brand for the italic slant, then paste it
        # back at the SAME offset. (It used to paste at (0, 0), which put the
        # brand at the TOP-left instead of bottom-left.)
        strip_top = max(0, my - bsize)
        brand_layer = _shear_x(brand_layer.crop((0, strip_top, width, height)), -0.18)
        img.paste(brand_layer, (0, strip_top), brand_layer)

    return img


def _rgb(hexstr):
    h = (hexstr or '#ffffff').lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def render(opts):
    """Render one reel/story. opts keys (all optional except media/text):
      media          path or http(s) URL of an image or video
      text           Persian/Arabic text (one message = one reel)
      mode           'reel' | 'story'
      ratio          '9:16' | '4:5' | '1:1' | '16:9'  (default 9:16)
      brand          watermark text (default from config: DOKHTAARI)
      music          music id or path (looped, seamless)
      music_loop_sec loop length of the chosen music (for seamless loop)
      music_min_sec / music_max_sec  reel duration bounds
      caption_mode   bool — 50% dark overlay + brand (sent with caption)
      vocal          bool — enable Audio8 Persian TTS on the video
      voice_text     text the vocal should speak (defaults to text)
      out            output mp4 path
      fonts_dir      where the .ttf files live
      light          per-clip light preset name
      motion         per-photo camera move: still|push-in|pull-out|drift|pan-up
      per_part_sec   seconds per text part (default 5)
    Returns the output path.
    """
    from PIL import Image
    fonts_dir = opts['fonts_dir']
    W, H, _ = SIZE_PRESETS.get(opts.get('ratio', '9:16'), SIZE_PRESETS['9:16'])
    text = (opts.get('text') or '').strip()
    mode = opts.get('mode', 'reel')
    # Brand watermark is reels-only (owner rule): stories never carry it,
    # even when the job/config supplies a brand.
    if mode != 'reel':
        opts = {**opts, 'brand': ''}
    per_part = float(opts.get('per_part_sec', PER_PART_SEC))

    parts = split_into_parts(text, PART_CHARS) if text else ['']
    n = len(parts)
    # Duration: multi-part reels respect the music's min/max window.
    base = n * per_part
    loop_sec = float(opts.get('music_loop_sec') or 0)
    mn = opts.get('music_min_sec'); mx = opts.get('music_max_sec')
    total = base
    if mn is not None and total < float(mn):
        total = float(mn)
    if mx is not None and total > float(mx):
        total = float(mx)
    if loop_sec > 0:
        # Snap to a whole number of music loops for a seamless loop.
        total = max(total, loop_sec)
        total = round(total / loop_sec) * loop_sec
    total = max(1.0, total)

    tmp = tempfile.mkdtemp(prefix='rr_')
    media = opts['media']
    light = light_filter(opts.get('light'))

    # --- Build the background (looped/trimmed, ratio-cropped) video -------
    bg_path = os.path.join(tmp, 'bg.mp4')
    if _is_video(media):
        scale_crop = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H}")
        vf = scale_crop + (f",{light}" if light else "")
        _run(['ffmpeg', '-y', '-stream_loop', '-1', '-i', media,
              '-an', '-vf', vf, '-t', f'{total:.2f}', '-pix_fmt', 'yuv420p',
              '-r', '30', bg_path])
    else:
        # Still photo: bring it to life with the entry's slow camera move
        # (push-in / pull-out / drift / pan-up), or keep it still.
        vf = motion_filter(opts.get('motion') or 'still', W, H, total, light)
        _run(['ffmpeg', '-y', '-loop', '1', '-framerate', '30', '-i', media,
              '-vf', vf, '-t', f'{total:.2f}', '-pix_fmt', 'yuv420p',
              '-r', '30', bg_path])

    # --- Build one overlay PNG per text part -----------------------------
    ov_paths = []
    for i, part in enumerate(parts):
        ov = build_overlay(part, W, H, opts)
        p = os.path.join(tmp, f'ov{i}.png')
        ov.save(p)
        ov_paths.append(p)

    # --- Composite overlays (time-windowed) onto background --------------
    raw_path = os.path.join(tmp, 'raw.mp4')
    if len(ov_paths) == 1:
        _run(['ffmpeg', '-y', '-i', bg_path, '-i', ov_paths[0],
              '-filter_complex', '[0][1]overlay=format=auto',
              '-pix_fmt', 'yuv420p', '-r', '30', raw_path])
    else:
        inputs = ['ffmpeg', '-y', '-i', bg_path]
        filt = ''
        last = '[0]'
        for i, op in enumerate(ov_paths):
            inputs += ['-i', op]
            start = i * per_part
            end = start + per_part
            outlbl = f'[v{i}]' if i < len(ov_paths) - 1 else '[vout]'
            filt += f'{last}[{i+1}]overlay=format=auto:enable=\'between(t,{start:.2f},{end:.2f})\'{outlbl};'
            last = outlbl
        _run(inputs + ['-filter_complex', filt.rstrip(';'),
                       '-map', '[vout]', '-pix_fmt', 'yuv420p', '-r', '30', raw_path])

    # --- Audio: music loop (+ optional vocal) ----------------------------
    out_path = opts.get('out', 'render.mp4')
    audio_args = _build_audio(raw_path, opts, total, tmp)
    _run(['ffmpeg', '-y', '-i', raw_path] + audio_args +
         ['-t', f'{total:.2f}', '-movflags', '+faststart', '-pix_fmt', 'yuv420p', out_path])

    return out_path


def _build_audio(raw_path, opts, total, tmp):
    music = opts.get('music')
    args = []
    if not music or (not str(music).startswith(('http://', 'https://')) and not os.path.exists(music)):
        # silent track so the container still has audio
        return ['-f', 'lavfi', '-i', f'anullsrc=r=44100:cl=stereo:d={total:.2f}']
    looped = os.path.join(tmp, 'music_loop.wav')
    _run(['ffmpeg', '-y', '-stream_loop', '-1', '-i', music,
          '-t', f'{total:.2f}', '-c', 'copy', looped])
    if opts.get('vocal') and opts.get('voice_text'):
        from audio8 import synth_vocal
        vocal_path = synth_vocal(opts['voice_text'], opts, tmp)
        if vocal_path and os.path.exists(vocal_path):
            # duck music under vocal
            args = ['-i', looped, '-i', vocal_path,
                    '-filter_complex',
                    "[0:a]volume=0.45[mus];[1:a]volume=0.9[vc];"
                    "[mus][vc]amix=inputs=2:duration=first[a]",
                    '-map', '0:v', '-map', '[a]']
            return args
    args = ['-i', looped, '-map', '0:v', '-map', '1:a?', '-c:a', 'aac', '-b:a', '192k']
    return args


def _is_video(path):
    ext = os.path.splitext(str(path).split('?')[0])[1].lower()
    return ext in ('.mp4', '.mov', '.webm', '.mkv', '.avi', '.m4v')


def render_from_json(spec_path, out_path):
    with open(spec_path, 'r', encoding='utf-8') as f:
        spec = json.load(f)
    spec.setdefault('out', out_path)
    return render(spec)
