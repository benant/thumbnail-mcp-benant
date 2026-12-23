"""Thumbnail rendering engine (Pillow).

Templates inspired by the feature set of thumbnail-easy.com
(photo+text, colour background, card/frame, handwriting),
re-implemented from scratch.  ``*emphasis*`` in the title is
highlighted, and long titles shrink automatically to fit.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

BASE = Path(__file__).resolve().parent
FONT_DIR = BASE / "fonts"

SIZES = {
    "square": (1080, 1080),      # 네이버 블로그 정사각
    "blog": (1600, 900),         # 블로그 가로 16:9
    "youtube": (1280, 720),      # 유튜브 썸네일
    "portrait": (1080, 1350),    # 인스타 피드 4:5
    "story": (1080, 1920),       # 쇼츠/릴스 커버 9:16
}

TEMPLATES = {
    "photo": "사진 위 글 — 사진 위에 어두운 오버레이와 큰 제목",
    "color": "색 배경 — 그라데이션 배경에 흰 제목",
    "card": "카드/프레임 — 흰 카드 안에 사진과 제목",
    "handwriting": "손글씨 감성 — 종이 배경, 손글씨 폰트, 형광펜 강조",
}

# template -> (title font file, variation, subtitle font file, variation)
_FONTS = {
    "photo": ("BlackHanSans-Regular.ttf", None, "NotoSansKR.ttf", "Medium"),
    "color": ("BlackHanSans-Regular.ttf", None, "NotoSansKR.ttf", "Medium"),
    "card": ("Jua-Regular.ttf", None, "NotoSansKR.ttf", "Regular"),
    "handwriting": ("Gaegu-Bold.ttf", None, "Gaegu-Regular.ttf", None),
}

_SYSTEM_FALLBACKS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]

# Bundled fonts are included in the PyPI package. When they are missing
# (e.g. installed from a git clone, where the TTFs are not in the repo),
# download the same OFL fonts once from the official google/fonts repo
# into a user cache. Set THUMBNAIL_MCP_NO_FONT_DOWNLOAD=1 to disable.
_FONT_URLS = {
    "BlackHanSans-Regular.ttf":
        "https://raw.githubusercontent.com/google/fonts/main/ofl/blackhansans/BlackHanSans-Regular.ttf",
    "Jua-Regular.ttf":
        "https://raw.githubusercontent.com/google/fonts/main/ofl/jua/Jua-Regular.ttf",
    "Gaegu-Regular.ttf":
        "https://raw.githubusercontent.com/google/fonts/main/ofl/gaegu/Gaegu-Regular.ttf",
    "Gaegu-Bold.ttf":
        "https://raw.githubusercontent.com/google/fonts/main/ofl/gaegu/Gaegu-Bold.ttf",
    "NotoSansKR.ttf":
        "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanskr/NotoSansKR%5Bwght%5D.ttf",
}


def _download_font(filename: str) -> Path | None:
    url = _FONT_URLS.get(filename)
    if not url or os.environ.get("THUMBNAIL_MCP_NO_FONT_DOWNLOAD"):
        return None
    cache = Path(os.environ.get(
        "THUMBNAIL_MCP_FONT_CACHE",
        Path.home() / ".cache" / "thumbnail-mcp-benant" / "fonts"))
    dest = cache / filename
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    try:
        import urllib.request
        cache.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=30) as resp, open(tmp, "wb") as fh:
            fh.write(resp.read())
        tmp.replace(dest)
        return dest
    except Exception:
        return None


def _font(filename: str, size: int, variation: str | None = None) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / filename
    if not path.exists():
        downloaded = _download_font(filename)
        if downloaded is not None:
            path = downloaded
        else:
            for fb in _SYSTEM_FALLBACKS:
                if os.path.exists(fb):
                    path = Path(fb)
                    break
    font = ImageFont.truetype(str(path), size)
    if variation:
        try:
            font.set_variation_by_name(variation)
        except Exception:
            pass
    return font


def parse_color(value, default):
    if not value:
        return default
    v = str(value).strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if len(v) != 6:
        return default
    try:
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def _darken(c, f=0.55):
    return tuple(int(x * f) for x in c)


def _lighten(c, f=0.35):
    return tuple(int(x + (255 - x) * f) for x in c)


# ---------------------------------------------------------------- text layout
_EMPH = re.compile(r"\*+([^*]+)\*+")


def parse_emphasis(text: str):
    """'안녕 *세상*' -> [('안녕 ', False), ('세상', True)]"""
    out, pos = [], 0
    for m in _EMPH.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False))
        out.append((m.group(1), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    return out or [(text, False)]


def _chars(text):
    chars = []
    for seg, emph in parse_emphasis(text):
        chars.extend((ch, emph) for ch in seg)
    return chars


def _wrap(chars, font, max_w, draw):
    """Greedy wrap; Korean text has no spaces, so wrap per character
    but prefer breaking at the last space when one is nearby."""
    lines, line, line_w = [], [], 0.0
    widths = {ch: draw.textlength(ch, font=font) for ch, _ in chars}

    def flush(upto=None):
        nonlocal line, line_w
        take = line if upto is None else line[:upto]
        rest = [] if upto is None else line[upto:]
        while take and take[0][0] == " ":
            take = take[1:]
        while take and take[-1][0] == " ":
            take = take[:-1]
        if take:
            lines.append(take)
        line = [c for c in rest if not (not line and c[0] == " ")]
        while line and line[0][0] == " ":
            line = line[1:]
        line_w = sum(widths[c[0]] for c in line)

    for ch, emph in chars:
        if ch == "\n":
            flush()
            continue
        w = widths[ch]
        if line and line_w + w > max_w:
            # break at last space if it is in the latter half of the line
            sp = max((i for i, c in enumerate(line) if c[0] == " "), default=-1)
            if sp > len(line) * 0.45:
                flush(sp)
            else:
                flush()
            if ch == " ":
                continue
        line.append((ch, emph))
        line_w += w
    flush()
    return lines


def _fit(text, filename, variation, max_w, max_h, start_size, max_lines, draw):
    """Shrink font until wrapped text fits box and line budget."""
    size = start_size
    while size >= 24:
        font = _font(filename, size, variation)
        lines = _wrap(_chars(text), font, max_w, draw)
        line_h = size * 1.22
        if len(lines) <= max_lines and line_h * len(lines) <= max_h:
            return font, lines, line_h
        size -= 4 if size > 80 else 2
    font = _font(filename, 24, variation)
    return font, _wrap(_chars(text), font, max_w, draw), 24 * 1.22


def _runs(line):
    runs = []
    for ch, emph in line:
        if runs and runs[-1][1] == emph:
            runs[-1][0] += ch
        else:
            runs.append([ch, emph])
    return runs


def _draw_lines(draw, lines, font, line_h, cx, top, color, accent,
                align="center", left=None, stroke=0, stroke_fill=None,
                marker=None):
    y = top
    for line in lines:
        runs = _runs(line)
        widths = [draw.textlength(t, font=font) for t, _ in runs]
        total = sum(widths)
        x = (left if left is not None else cx - total / 2) if align == "left" else cx - total / 2
        if marker:  # 형광펜: 강조 구간 뒤에 반투명 띠
            mx = x
            for (t, emph), w in zip(runs, widths):
                if emph:
                    pad = font.size * 0.08
                    draw.rounded_rectangle(
                        [mx - pad, y + font.size * 0.52, mx + w + pad, y + font.size * 1.08],
                        radius=int(font.size * 0.14), fill=marker)
                mx += w
        for (t, emph), w in zip(runs, widths):
            draw.text((x, y), t, font=font, fill=accent if emph else color,
                      stroke_width=stroke, stroke_fill=stroke_fill)
            x += w
        y += line_h
    return y


# ---------------------------------------------------------------- backgrounds
def _gradient(w, h, top, bottom):
    img = Image.new("RGB", (w, h), top)
    px = img.load()
    # build a 1px-wide column then resize: fast vertical gradient
    col = Image.new("RGB", (1, h))
    cp = col.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        cp[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return col.resize((w, h))


def _cover(path, w, h, focal_x=0.5, focal_y=0.5):
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    scale = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * scale), math.ceil(img.height * scale)),
                     Image.LANCZOS)
    x = int((img.width - w) * min(max(focal_x, 0), 1))
    y = int((img.height - h) * min(max(focal_y, 0), 1))
    return img.crop((x, y, x + w, y + h))


def _circles(img, color, alpha=36):
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    w, h = img.size
    for cx, cy, r in [(0.92, 0.05, 0.34), (0.05, 0.95, 0.26), (0.85, 0.9, 0.14)]:
        R = r * min(w, h) * 1.6
        d.ellipse([cx * w - R, cy * h - R, cx * w + R, cy * h + R],
                  fill=color + (alpha,))
    img.alpha_composite(ov)


def _rounded_mask(w, h, radius):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius, fill=255)
    return m


# ---------------------------------------------------------------- templates
def _text_block(img, title, subtitle, template, box, color, accent, sub_color,
                stroke=0, stroke_fill=None, marker=None, align="center"):
    """box = (x, y, w, h) area reserved for title+subtitle. Returns bottom y."""
    x, y, bw, bh = box
    draw = ImageDraw.Draw(img, "RGBA")
    tf, tv, sf, sv = _FONTS[template]
    landscape = img.width > img.height
    max_lines = 3 if landscape else 4
    sub_h = bh * 0.20 if subtitle else 0
    factor = (0.19 if landscape else 0.165) if template == "handwriting" \
        else (0.20 if landscape else 0.145)
    start = int(min(img.width, img.height) * factor)
    font, lines, line_h = _fit(title, tf, tv, bw, bh - sub_h, start, max_lines, draw)
    title_h = line_h * len(lines)
    top = y + max((bh - sub_h - title_h) / 2, 0)
    bottom = _draw_lines(draw, lines, font, line_h, x + bw / 2, top, color, accent,
                         align=align, left=x if align == "left" else None,
                         stroke=stroke, stroke_fill=stroke_fill, marker=marker)
    if subtitle:
        s_start = max(int(font.size * 0.42), 26)
        sfont, slines, sline_h = _fit(subtitle, sf, sv, bw, sub_h + bh * 0.06,
                                      s_start, 2, draw)
        _draw_lines(draw, slines, sfont, sline_h, x + bw / 2,
                    bottom + bh * 0.035, sub_color, accent,
                    align=align, left=x if align == "left" else None,
                    stroke=stroke, stroke_fill=stroke_fill)
    return bottom


def _tpl_photo(img, title, subtitle, image_path, opt):
    w, h = img.size
    if image_path:
        img.paste(_cover(image_path, w, h, opt["focal_x"], opt["focal_y"]), (0, 0))
    else:
        img.paste(_gradient(w, h, (38, 32, 84), (16, 14, 40)), (0, 0))
        _circles(img, (140, 130, 255), 60)
    # dark overlay: stronger towards the bottom
    ov = Image.new("RGBA", (1, h))
    op = ov.load()
    for yy in range(h):
        t = yy / max(h - 1, 1)
        op[0, yy] = (8, 8, 20, int(70 + 165 * t ** 1.6))
    img.alpha_composite(ov.resize((w, h)))
    accent = opt["accent"] or (255, 228, 92)
    pad = int(w * 0.07)
    # accent bar
    draw = ImageDraw.Draw(img, "RGBA")
    bar_w, bar_y = int(w * 0.09), int(h * 0.565)
    draw.rounded_rectangle([w / 2 - bar_w / 2, bar_y, w / 2 + bar_w / 2, bar_y + max(8, h // 90)],
                           radius=6, fill=accent + (255,))
    _text_block(img, title, subtitle, "photo",
                (pad, int(h * 0.60), w - 2 * pad, int(h * 0.36)),
                (255, 255, 255), accent, (235, 235, 245),
                stroke=max(2, w // 420), stroke_fill=(10, 10, 25))


def _tpl_color(img, title, subtitle, image_path, opt):
    w, h = img.size
    base = opt["bg"] or (91, 91, 214)
    img.paste(_gradient(w, h, _lighten(base, 0.18), _darken(base, 0.62)), (0, 0))
    if image_path:  # 사진은 은은한 배경으로만
        photo = _cover(image_path, w, h, opt["focal_x"], opt["focal_y"]).convert("RGBA")
        photo.putalpha(70)
        img.alpha_composite(photo)
    _circles(img, (255, 255, 255), 30)
    accent = opt["accent"] or (255, 228, 92)
    pad = int(w * 0.08)
    _text_block(img, title, subtitle, "color",
                (pad, int(h * 0.16), w - 2 * pad, int(h * 0.68)),
                (255, 255, 255), accent, (240, 240, 255))


def _tpl_card(img, title, subtitle, image_path, opt):
    w, h = img.size
    bg = opt["bg"] or (233, 235, 247)
    img.paste(Image.new("RGB", (w, h), bg), (0, 0))
    _circles(img, (91, 91, 214), 26)
    m = int(min(w, h) * 0.055)
    radius = int(min(w, h) * 0.045)
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [m, m + 14, w - m, h - m + 14], radius, fill=(30, 30, 70, 90))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(18)))
    card = Image.new("RGBA", (w - 2 * m, h - 2 * m), (255, 255, 255, 255))
    img.paste(card, (m, m), _rounded_mask(card.width, card.height, radius))
    accent = opt["accent"] or (91, 91, 214)
    text_top = m
    if image_path:
        ih = int((h - 2 * m) * (0.46 if h >= w else 0.52))
        photo = _cover(image_path, w - 2 * m, ih, opt["focal_x"], opt["focal_y"])
        mask = Image.new("L", photo.size, 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, photo.width - 1, photo.height + radius], radius, fill=255)
        img.paste(photo, (m, m), mask)
        text_top = m + ih
    else:
        draw = ImageDraw.Draw(img, "RGBA")
        draw.rounded_rectangle([m, m, w - m, m + int(h * 0.035) + radius], radius,
                               fill=accent + (255,))
        draw.rectangle([m, m + radius, w - m, m + int(h * 0.035) + radius],
                       fill=accent + (255,))
        text_top = m + int(h * 0.06)
    pad = int(w * 0.075)
    _text_block(img, title, subtitle, "card",
                (m + pad, text_top + int(h * 0.02), w - 2 * m - 2 * pad,
                 h - m - text_top - int(h * 0.05)),
                (23, 23, 42), accent, (105, 108, 130))


def _tpl_handwriting(img, title, subtitle, image_path, opt):
    w, h = img.size
    paper = opt["bg"] or (255, 248, 231)
    img.paste(Image.new("RGB", (w, h), paper), (0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    step = max(46, h // 16)
    for yy in range(step, h, step):  # 공책 줄
        draw.line([(0, yy), (w, yy)], fill=(190, 205, 225, 90), width=2)
    # 마스킹 테이프
    for cx, ang in [(w * 0.14, -24), (w * 0.86, 20)]:
        tape = Image.new("RGBA", (int(w * 0.24), int(h * 0.045) + 18), (255, 214, 130, 165))
        tape = tape.rotate(ang, expand=True, resample=Image.BICUBIC)
        img.alpha_composite(tape, (int(cx - tape.width / 2), int(h * 0.012)))
    text_top = int(h * 0.10)
    if image_path:  # 폴라로이드 사진
        pw, ph = int(w * 0.62), int(h * 0.40)
        frame = Image.new("RGBA", (pw + 36, ph + 84), (255, 255, 255, 255))
        frame.paste(_cover(image_path, pw, ph, opt["focal_x"], opt["focal_y"]), (18, 18))
        frame = frame.rotate(-2.5, expand=True, resample=Image.BICUBIC)
        img.alpha_composite(frame, ((w - frame.width) // 2, int(h * 0.07)))
        text_top = int(h * 0.07) + frame.height + int(h * 0.015)
    pad = int(w * 0.08)
    _text_block(img, title, subtitle, "handwriting",
                (pad, text_top, w - 2 * pad, h - text_top - int(h * 0.06)),
                (43, 33, 24), (43, 33, 24), (122, 96, 70),
                marker=(255, 224, 92, 190))


_RENDERERS = {
    "photo": _tpl_photo,
    "color": _tpl_color,
    "card": _tpl_card,
    "handwriting": _tpl_handwriting,
}


def resolve_size(size):
    if size is None:
        return SIZES["square"]
    if isinstance(size, (list, tuple)) and len(size) == 2:
        return int(size[0]), int(size[1])
    s = str(size).strip().lower()
    if s in SIZES:
        return SIZES[s]
    m = re.fullmatch(r"(\d+)\s*[x×]\s*(\d+)", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    raise ValueError(f"unknown size: {size!r} (use {', '.join(SIZES)} or '1080x1080')")


def make_thumbnail(title, subtitle=None, image_path=None, template="photo",
                   size="square", output_path=None, bg_color=None,
                   accent_color=None, focal_x=0.5, focal_y=0.5):
    if template not in _RENDERERS:
        raise ValueError(f"unknown template: {template!r} (use {', '.join(_RENDERERS)})")
    if not title or not str(title).strip():
        raise ValueError("title is required")
    if image_path:
        image_path = str(Path(image_path).expanduser())
        if not os.path.exists(image_path):
            raise ValueError(f"image not found: {image_path}")
    w, h = resolve_size(size)
    img = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    opt = {
        "bg": parse_color(bg_color, None),
        "accent": parse_color(accent_color, None),
        "focal_x": float(focal_x), "focal_y": float(focal_y),
    }
    _RENDERERS[template](img, str(title), subtitle, image_path, opt)
    out = Path(output_path).expanduser() if output_path else Path.cwd() / "thumbnail.png"
    if out.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        out = out.with_suffix(".png")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out)
    return {
        "output_path": str(out.resolve()),
        "template": template,
        "width": w, "height": h,
        "bytes": out.stat().st_size,
    }
