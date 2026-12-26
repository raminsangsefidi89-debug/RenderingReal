#!/usr/bin/env python3
"""Persian/Arabic text shaping + layout for the RenderingReel renderer.

Reuses the proven HarfBuzz (uharfbuzz) + FreeType (freetype-py) approach from
the RaminArtwork confession renderer so Persian joins and RTL ordering match a
browser exactly, plus Noto Color Emoji rasterization for inline emoji.

This module only *draws onto a Pillow canvas* (text + soft shadow + inline
emoji). Compositing onto video frames is done by renderer.py via ffmpeg, so no
per-frame Python work is needed — a single transparent overlay PNG is built per
text part and composited in the video pipeline.
"""
import os
import unicodedata

ARABIC_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
                 (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
PERSIAN_CHARS = set('ییکگچپژ')


def font_path_map(fonts_dir):
    return {
        # Default reel font: Doran ExtraBold (owner's pick). Bold/Regular are
        # registered too so other weights never fall back to another family.
        'doran': {400: 'Doran-Regular.ttf', 700: 'Doran-Bold.ttf',
                  800: 'Doran-ExtraBold.ttf', 900: 'Doran-ExtraBold.ttf'},
        'estedad': {400: 'Estedad-400.ttf', 600: 'Estedad-600.ttf',
                    700: 'Estedad-700.ttf', 900: 'Estedad-900.ttf'},
        'vazirmatn': {400: 'Vazirmatn-400.ttf', 700: 'Vazirmatn-700.ttf',
                      900: 'Vazirmatn-900.ttf'},
        'iransansx': {400: 'IRANSansX-400.ttf', 700: 'IRANSansX-700.ttf'},
        # Bot/Maker historically call this 'iransans'; both map to IRANSansX.
        'iransans': {400: 'IRANSansX-400.ttf', 700: 'IRANSansX-700.ttf'},
    }


def resolve_font(fonts_dir, font_id, weight):
    table = font_path_map(fonts_dir)
    files = table.get(font_id) or table['estedad']
    def nearest(available, wanted):
        return min(available, key=lambda w: (abs(w - wanted), w))
    name = files[nearest(list(files), weight)]
    path = os.path.join(fonts_dir, name)
    if os.path.exists(path):
        return path
    # Fall back through the other registered families before giving up.
    for fam in table.values():
        for fn in fam.values():
            cand = os.path.join(fonts_dir, fn)
            if os.path.exists(cand):
                return cand
    return path


def detect_rtl(text):
    for ch in text:
        if not ch.strip():
            continue
        b = unicodedata.bidirectional(ch)
        if b in ('R', 'AL', 'RLE', 'RLI', 'RLO'):
            return True
        if b in ('L', 'LRE', 'LRI', 'LRO'):
            return False
    return any(any(lo <= ord(c) <= hi for lo, hi in ARABIC_RANGES) for c in text)


EMOJI_PLACEHOLDER = '\ufffc'


def _is_emoji_base(ch):
    o = ord(ch)
    return (0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF or
            0x2300 <= o <= 0x23FF or 0x2194 <= o <= 0x21AA or
            0x25AA <= o <= 0x25FE or 0x2934 <= o <= 0x2935 or
            0x2B05 <= o <= 0x2B55 or o in (0x203C, 0x2049, 0x2122, 0x2139,
                                           0x2328, 0x3030, 0x303D, 0x3297, 0x3299, 0x24C2))


def split_emoji_clusters(text):
    clusters, i, n = [], 0, len(text)
    while i < n:
        ch, o = text[i], ord(text[i])
        if 0x1F1E6 <= o <= 0x1F1FF:
            j = i + 2 if i + 1 < n and 0x1F1E6 <= ord(text[i+1]) <= 0x1F1FF else i + 1
            clusters.append(text[i:j]); i = j; continue
        if ch in '#*0123456789':
            j = i + 1
            if j < n and ord(text[j]) == 0xFE0F: j += 1
            if j < n and ord(text[j]) == 0x20E3:
                clusters.append(text[i:j+1]); i = j + 1; continue
            clusters.append(ch); i += 1; continue
        if _is_emoji_base(ch):
            j = i + 1
            while j < n and (0x1F3FB <= ord(text[j]) <= 0x1F3FF or ord(text[j]) in (0xFE0F, 0xFE0E, 0x20E3)):
                j += 1
            while j + 1 < n and ord(text[j]) == 0x200D and _is_emoji_base(text[j+1]):
                j += 2
                while j < n and (0x1F3FB <= ord(text[j]) <= 0x1F3FF or ord(text[j]) in (0xFE0F, 0xFE0E)):
                    j += 1
            clusters.append(text[i:j]); i = j; continue
        if i + 1 < n and ord(text[i+1]) == 0xFE0F and unicodedata.category(ch)[0] in ('S', 'P', 'L', 'N'):
            clusters.append(text[i:i+2]); i += 2; continue
        clusters.append(ch); i += 1
    return clusters


def is_emoji_cluster(cluster):
    if not cluster:
        return False
    if any(ord(c) in (0x20E3, 0xFE0F) for c in cluster):
        return True
    return _is_emoji_base(cluster[0])


class EmojiRenderer:
    """Rasterizes color emoji from bundled Noto Color Emoji (SVG) font."""

    def __init__(self, fonts_dir):
        self._fonts_dir = fonts_dir
        self._ready = None
        self._tiles, self._doc_trees = {}, {}

    def _font_file(self):
        return os.path.join(self._fonts_dir, 'NotoColorEmoji.ttf')

    def _load(self):
        if self._ready is not None:
            return self._ready
        self._ready = False
        try:
            import uharfbuzz
            from fontTools.ttLib import TTFont
            path = self._font_file()
            if not os.path.exists(path):
                return False
            self._font = TTFont(path)
            self._by_gid = {}
            for doc in self._font['SVG '].docList:
                for gid in range(doc.startGlyphID, doc.endGlyphID + 1):
                    self._by_gid[gid] = doc
            face = uharfbuzz.Face(uharfbuzz.Blob.from_file_path(path))
            self._hb_font = uharfbuzz.Font(face)
            self._hb_font.scale = (face.upem, face.upem)
            self._ready = True
        except Exception:
            self._ready = False
        return self._ready

    def _doc_tree(self, doc):
        import copy
        import xml.etree.ElementTree as ET
        key = (doc.startGlyphID, doc.endGlyphID)
        if key not in self._doc_trees:
            data = doc.data.decode('utf-8', 'replace') if isinstance(doc.data, bytes) else doc.data
            self._doc_trees[key] = ET.fromstring(data)
        return self._doc_trees[key]

    def tile(self, cluster):
        if cluster in self._tiles:
            return self._tiles[cluster]
        result = self._rasterize(cluster) if self._load() else None
        self._tiles[cluster] = result
        return result

    def _rasterize(self, cluster):
        import copy
        import io
        import xml.etree.ElementTree as ET
        import resvg_py
        import uharfbuzz
        from PIL import Image
        ns = 'http://www.w3.org/2000/svg'
        ET.register_namespace('', ns)
        buf = uharfbuzz.Buffer()
        buf.add_str(cluster)
        buf.guess_segment_properties()
        uharfbuzz.shape(self._hb_font, buf)
        if not buf.glyph_infos:
            return None
        gid = buf.glyph_infos[0].codepoint
        doc = self._by_gid.get(gid)
        if doc is None:
            return None
        root = self._doc_tree(doc)
        want = 'glyph' + str(gid)
        groups = [el for el in root.iter('{' + ns + '}g') if (el.get('id') or '') == want]
        if not groups:
            return None
        svg = ET.Element('{' + ns + '}svg', {'viewBox': '-1280 -1400 2560 2800',
                                             'width': '2560', 'height': '2800'})
        defs = root.find('{' + ns + '}defs')
        if defs is not None:
            svg.append(copy.deepcopy(defs))
        for group in groups:
            svg.append(copy.deepcopy(group))
        svg_string = ET.tostring(svg, encoding='unicode')
        png = resvg_py.svg_to_bytes(svg_string=svg_string, width=256, height=256)
        img = Image.open(io.BytesIO(png)).convert('RGBA')
        bbox = img.getbbox()
        return img.crop(bbox) if bbox else None


class TextPainter:
    """HarfBuzz-shaped, FreeType-rasterized text for one font+size."""

    _cache = {}

    def __init__(self, path, size, fonts_dir):
        self.path, self.size = path, size
        self._emoji = EmojiRenderer(fonts_dir)
        key = (path, size)
        if key not in TextPainter._cache:
            import freetype, uharfbuzz
            hb_face = uharfbuzz.Face(uharfbuzz.Blob.from_file_path(path))
            hb_font = uharfbuzz.Font(hb_face)
            hb_font.scale = (hb_face.upem, hb_face.upem)
            face = freetype.Face(path)
            face.set_pixel_sizes(0, size)
            TextPainter._cache[key] = (hb_face, hb_font, face)
        self.hb_face, self.hb_font, self.face = TextPainter._cache[key]
        self.scale = size / self.hb_face.upem
        self.ascender = self.face.size.ascender / 64.0
        self.descender = -self.face.size.descender / 64.0

    def shape(self, text):
        import uharfbuzz
        emoji_at, shaped_parts, index = {}, [], 0
        for cluster in split_emoji_clusters(text):
            if is_emoji_cluster(cluster):
                emoji_at[index] = cluster
                shaped_parts.append(EMOJI_PLACEHOLDER)
                index += 1
            else:
                shaped_parts.append(cluster)
                index += len(cluster)
        shaped_text = ''.join(shaped_parts)
        rtl = detect_rtl(text)
        buf = uharfbuzz.Buffer()
        buf.add_str(shaped_text)
        buf.direction = 'RTL' if rtl else 'LTR'
        if any(any(lo <= ord(c) <= hi for lo, hi in ARABIC_RANGES) for c in text):
            buf.script = 'Arab'
            buf.language = 'fa' if (PERSIAN_CHARS & set(text)) else 'ar'
        else:
            buf.script = 'Latn'
        uharfbuzz.shape(self.hb_font, buf)
        glyphs, total = [], 0.0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            adv = pos.x_advance * self.scale
            if info.cluster in emoji_at:
                adv = self.size * 1.08
            glyphs.append((info.codepoint, adv, pos.x_offset * self.scale,
                           pos.y_offset * self.scale, info.cluster))
            total += adv
        return rtl, glyphs, total, emoji_at

    def measure(self, text):
        return self.shape(text)[2]

    def _glyph_image(self, glyph_id):
        self.face.load_glyph(glyph_id)
        return self.face.glyph

    def draw_line(self, canvas, text, x, baseline_y, rgb, shadow=True):
        from PIL import Image
        rtl, glyphs, total, emoji_at = self.shape(text)
        if not glyphs:
            return total
        mask = Image.new('L', canvas.size, 0)
        emoji_slots = []
        cursor = float(x)
        for glyph_id, adv, x_off, y_off, cluster in glyphs:
            if cluster in emoji_at:
                emoji_slots.append((emoji_at[cluster], cursor + x_off, adv))
                cursor += adv
                continue
            glyph = self._glyph_image(glyph_id)
            bitmap = glyph.bitmap
            w, h, pitch = bitmap.width, bitmap.rows, bitmap.pitch
            if w > 0 and h > 0:
                raw = bytes(bitmap.buffer)
                if pitch < 0:
                    raw = b''.join(raw[i*(-pitch):(i+1)*(-pitch)] for i in range(h))
                    pitch = -pitch
                if pitch != w:
                    raw = b''.join(raw[i*pitch:i*pitch+w] for i in range(h))
                glyph_img = Image.frombytes('L', (w, h), raw)
                dx = int(round(cursor + x_off + glyph.bitmap_left))
                dy = int(round(baseline_y - glyph.bitmap_top - y_off))
                mask.paste(glyph_img, (dx, dy), glyph_img)
            cursor += adv
        if shadow:
            shadow_mask = Image.new('L', canvas.size, 0)
            shadow_mask.paste(mask, (3, 4))
            shadow_mask = shadow_mask.point(lambda a: a * 150 // 255)
            canvas.paste(Image.new('RGB', canvas.size, (0, 0, 0)), (0, 0), shadow_mask)
        canvas.paste(Image.new('RGB', canvas.size, rgb), (0, 0), mask)
        for emoji, slot_x, adv in emoji_slots:
            tile = self._emoji.tile(emoji)
            if tile is None:
                continue
            target_h = max(8, int(round(self.size * 1.18)))
            tile = tile.resize((max(1, round(tile.width * target_h / tile.height)), target_h), Image.LANCZOS)
            dx = int(round(slot_x + adv / 2 - tile.width / 2))
            dy = int(round(baseline_y + self.size * 0.10 - tile.height))
            if shadow:
                shade = Image.new('RGBA', tile.size, (0, 0, 0, 0))
                shade.putalpha(tile.getchannel('A').point(lambda a: a * 150 // 255))
                canvas.paste(shade, (dx + 3, dy + 4), shade)
            canvas.paste(tile, (dx, dy), tile.getchannel('A'))
        return total


def split_paragraphs(text):
    """Split into paragraphs on blank lines / single newlines, keep empties out."""
    raw = (text or '').replace('\r\n', '\n').split('\n')
    out, cur = [], []
    for line in raw:
        if line.strip() == '':
            if cur:
                out.append(' '.join(cur).strip())
                cur = []
        else:
            cur.append(line.strip())
    if cur:
        out.append(' '.join(cur).strip())
    return [p for p in out if p]


def wrap_paragraph(painter, paragraph, max_width, max_lines=None):
    """Greedy RTL/LTR-aware line wrap that never breaks a word in half."""
    words = paragraph.split(' ')
    lines, cur = [], ''
    for word in words:
        trial = word if not cur else cur + ' ' + word
        if painter.measure(trial) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
            if max_lines and len(lines) >= max_lines - 1:
                # dump the rest into the final line
                cur = (cur + ' ' + ' '.join(words[words.index(word)+1:])).strip()
                break
    if cur:
        lines.append(cur)
    return lines


def split_into_parts(text, part_chars):
    """Split long text into ~part_chars parts at PARAGRAPH boundaries
    (never mid-word). Each element is one 'part' shown for one 5s window."""
    paras = split_paragraphs(text)
    parts, cur, n = [], '', 0
    for p in paras:
        add = (cur + '\n' + p) if cur else p
        if len(add) > part_chars and cur:
            parts.append(cur)
            cur = p
        else:
            cur = add
    if cur:
        parts.append(cur)
    # Safety: if a single paragraph is itself longer than part_chars, hard-split
    # it at word boundaries.
    final = []
    for part in parts:
        if len(part) <= part_chars:
            final.append(part)
        else:
            words = part.split(' ')
            chunk, size = '', 0
            for w in words:
                if size + len(w) + 1 > part_chars and chunk:
                    final.append(chunk.strip())
                    chunk, size = w, len(w)
                else:
                    chunk = (chunk + ' ' + w) if chunk else w
                    size += len(w) + 1
            if chunk:
                final.append(chunk.strip())
    return final or ['']
