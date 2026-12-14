"""Visuels par scène : clips Pexels portrait (libres de droits) ou, à défaut, cartes animées générées."""
from __future__ import annotations

import random
from pathlib import Path

import requests

from .config import FPS, HEIGHT, WIDTH, Settings
from .util import ffmpeg, log

X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-an"]


# --------------------------------------------------------------------------- Pexels
def _pexels_pick(cfg: Settings, query: str, min_dur: float, used: set[int]) -> tuple[int, str] | None:
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": cfg.pexels_api_key},
        params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 15},
        timeout=20,
    )
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", []) if v["id"] not in used]
    # on préfère les clips assez longs pour la scène, mais on accepte les courts (bouclés) sinon
    for pool in ([v for v in videos if v.get("duration", 0) >= min_dur], videos):
        for v in pool:
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")
                     and f["height"] <= 2600]
            if not files:
                continue
            files.sort(key=lambda f: (f["height"] < f["width"], f["height"] < 1280, abs(f["height"] - HEIGHT)))
            return v["id"], files[0]["link"]
    return None


def _download(cfg: Settings, vid: int, url: str) -> Path:
    dest = cfg.cache_dir / "pexels" / f"{vid}.mp4"
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    return dest


def _from_pexels(cfg: Settings, query: str, frames: int, out: Path, used: set[int]) -> str | None:
    words = query.split()
    for q in dict.fromkeys([query, " ".join(words[:2]), "abstract technology"]):
        try:
            hit = _pexels_pick(cfg, q, frames / FPS, used)
        except Exception as e:
            log(f"Pexels indisponible ({type(e).__name__}: {e})")
            return None
        if hit:
            vid, url = hit
            src = _download(cfg, vid, url)
            vf = (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
                  f"crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1")
            ffmpeg(["-stream_loop", "-1", "-i", str(src), "-frames:v", str(frames), "-vf", vf, *X264, str(out)])
            used.add(vid)
            return f"pexels:{vid}"
    return None


# --------------------------------------------------------------------------- cartes générées
PALETTES = [
    ((18, 28, 78), (122, 40, 160)), ((8, 58, 70), (20, 150, 120)), ((72, 18, 42), (232, 104, 58)),
    ((14, 14, 42), (52, 96, 210)), ((40, 18, 72), (236, 72, 146)), ((20, 40, 30), (120, 190, 70)),
]


def _font(cfg: Settings, size: int):
    from PIL import ImageFont

    for c in (cfg.font_path, "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if c and Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default(size)


def _card_png(cfg: Settings, idx: int, text: str, path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFilter

    W, H = int(WIDTH * 1.3), int(HEIGHT * 1.3)
    c0, c1 = PALETTES[idx % len(PALETTES)]
    mask = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), c1), Image.new("RGB", (W, H), c0), mask).convert("RGBA")

    rng = random.Random(idx * 7919 + 13)
    blobs = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(blobs)
    for _ in range(6):
        r, cx, cy = rng.randint(180, 420), rng.randint(0, W), rng.randint(0, H)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, rng.randint(20, 55)))
    img = Image.alpha_composite(img, blobs.filter(ImageFilter.GaussianBlur(70)))

    if text:
        d = ImageDraw.Draw(img)
        words = text.upper().split()
        # taille de police telle que le mot le plus long tienne dans 700 px (marge pour le panoramique)
        ref = _font(cfg, 150)
        longest = max(d.textlength(w, font=ref) for w in words)
        font = _font(cfg, max(70, int(150 * min(1.0, 700 / max(longest, 1)))))
        lines, cur = [], ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if d.textlength(trial, font=font) > 700 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        lines.append(cur)
        d.multiline_text((W / 2, H / 2 - 120), "\n".join(lines), font=font, fill="white", anchor="mm",
                         align="center", stroke_width=9, stroke_fill=(10, 10, 30), spacing=18)
    img.convert("RGB").save(path)


def _from_card(cfg: Settings, idx: int, text: str, frames: int, out: Path) -> str:
    png = out.with_suffix(".png")
    _card_png(cfg, idx, text, png)
    # panoramique lent et fluide : l'image est 1,3x plus grande que le cadre
    px = 0.6 if idx % 2 == 0 else -0.6
    vf = (f"crop={WIDTH}:{HEIGHT}:"
          f"x='(iw-ow)/2+(iw-ow)/2*{px}*sin(2*PI*t/7+{idx})':"
          f"y='(ih-oh)/2+90*cos(2*PI*t/9+{idx})',setsar=1,format=yuv420p")
    ffmpeg(["-loop", "1", "-framerate", str(FPS), "-i", str(png), "-frames:v", str(frames),
            "-vf", vf, "-r", str(FPS), *X264, str(out)])
    return "generated"


# --------------------------------------------------------------------------- API
def make_clip(cfg: Settings, idx: int, scene: dict, frames: int, out: Path, used: set[int]) -> str:
    if cfg.style == "brainrot":
        from . import brainrot
        return "brainrot:" + brainrot.clip(cfg, idx, scene, frames, out)
    if cfg.pexels_api_key and not cfg.dry_run:
        src = _from_pexels(cfg, scene["visual_query"], frames, out, used)
        if src:
            return src
        log(f"scène {idx + 1} : pas de clip Pexels pour « {scene['visual_query']} », carte générée")
    return _from_card(cfg, idx, scene.get("on_screen_text", ""), frames, out)
