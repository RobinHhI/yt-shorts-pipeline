"""Briques communes des animations « science » : fond, textes, halo, polices."""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT_PATH = ""  # renseigné par le moteur de rendu (cfg.font_path)


def find_font() -> str:
    cands = [FONT_PATH, "arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"]
    for c in cands:
        if not c:
            continue
        try:
            ImageFont.truetype(c, 20)
            return c
        except OSError:
            continue
    return ""


@lru_cache(maxsize=64)
def _font(size: int):
    path = find_font()
    return ImageFont.truetype(path, size) if path else ImageFont.load_default()


def background() -> np.ndarray:
    yy = np.linspace(0, 1, H)[:, None]
    bg = np.zeros((H, W, 3), np.uint8)
    bg[..., 0] = (28 + 40 * yy).astype(np.uint8)
    bg[..., 1] = (12 + 14 * yy).astype(np.uint8)
    bg[..., 2] = (10 + 8 * yy).astype(np.uint8)
    return bg


def draw_header(bg: np.ndarray, title: str, subtitle: str) -> np.ndarray:
    im = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(im)

    def line(txt, y, size, fill):
        while size > 34 and d.textlength(txt, font=_font(size)) > W - 90:
            size -= 4
        w = d.textlength(txt, font=_font(size))
        d.text(((W - w) / 2, y), txt, font=_font(size), fill=fill, stroke_width=3, stroke_fill=(0, 0, 0))

    line(title.upper(), 95, 74, (255, 255, 255))
    if subtitle:
        line(subtitle, 190, 44, (255, 214, 64))
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


@lru_cache(maxsize=256)
def _sprite(txt: str, size: int, color: tuple) -> np.ndarray:
    f = _font(size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = tmp.textbbox((0, 0), txt, font=f, stroke_width=3)
    im = Image.new("RGBA", (r - l + 8, b - t + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - l, 4 - t), txt, font=f, fill=color + (255,), stroke_width=3, stroke_fill=(0, 0, 0, 255))
    return np.array(im)


def put_text(frame: np.ndarray, txt: str, cx: int, cy: int, size: int = 44, color=(255, 255, 255), anchor="c") -> None:
    sp = _sprite(txt, size, tuple(color))
    h, w = sp.shape[:2]
    x0 = cx - w // 2 if anchor == "c" else cx
    y0 = cy - h // 2
    x1, y1 = max(x0, 0), max(y0, 0)
    x2, y2 = min(x0 + w, W), min(y0 + h, H)
    if x2 <= x1 or y2 <= y1:
        return
    s = sp[y1 - y0:y2 - y0, x1 - x0:x2 - x0]
    a = s[..., 3:4].astype(np.float32) / 255.0
    roi = frame[y1:y2, x1:x2].astype(np.float32)
    frame[y1:y2, x1:x2] = (roi * (1 - a) + s[..., [2, 1, 0]].astype(np.float32) * a).astype(np.uint8)


def hue_color(h: float, s: float = 0.85, v: float = 1.0) -> tuple[int, int, int]:
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(b * 255), int(g * 255), int(r * 255))


def glow(layer: np.ndarray, gain: float = 1.6) -> np.ndarray:
    small = cv2.GaussianBlur(cv2.resize(layer, (W // 4, H // 4)), (0, 0), 6)
    return cv2.convertScaleAbs(cv2.resize(small, (W, H)), alpha=gain)


def line_aa(img, p0, p1, color, thick=3):
    """Segment antialiasé en coordonnées flottantes (précision 1/16 px)."""
    cv2.line(img, (int(p0[0] * 16), int(p0[1] * 16)), (int(p1[0] * 16), int(p1[1] * 16)), color, thick, cv2.LINE_AA, 4)


def polyline_aa(img, pts: np.ndarray, color, thick=3):
    p = (pts * 16).astype(np.int32).reshape(-1, 1, 2)
    cv2.polylines(img, [p], False, color, thick, cv2.LINE_AA, 4)


def smooth(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)
