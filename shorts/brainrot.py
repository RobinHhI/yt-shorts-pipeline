"""Style « brainrot » : personnages absurdes ORIGINAUX, montage saccadé, bruitages synthétiques.

Visuels : image générée par IA par scène (service gratuit Pollinations, sans clé) ou, en repli / hors-ligne,
personnage dessiné localement (formes aléatoires). Chaque image est animée par ffmpeg : zoom « punch »,
secousses, rotation des couleurs, flashs et décalage RGB.
"""
from __future__ import annotations

import array
import colorsys
import hashlib
import math
import random
import time
import urllib.parse
import wave
from pathlib import Path

import requests

from .config import FPS, HEIGHT, WIDTH, Settings
from .util import ffmpeg, log

SR = 44100
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an"]
CANVAS = (int(WIDTH * 1.5), int(HEIGHT * 1.5))  # marge pour zoom et secousses


# ------------------------------------------------------------------ personnage dessiné localement
def _rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0, min(1, s)), max(0, min(1, v)))
    return int(r * 255), int(g * 255), int(b * 255)


def _background(rng: random.Random, W: int, H: int):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    h0 = rng.random()
    a, b = _rgb(h0, 0.9, 1.0), _rgb(h0 + 0.5, 0.95, 0.45)
    step = rng.randint(70, 120)
    mode = rng.choice(["tunnel", "stripes", "checker"])
    if mode == "tunnel":
        cx, cy, r = W // 2, int(H * 0.45), int(math.hypot(W, H))
        i = 0
        while r > 0:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=a if i % 2 else b)
            r -= step
            i += 1
    elif mode == "stripes":
        for i, k in enumerate(range(-H, W + H, step)):
            d.polygon([(k, 0), (k + step, 0), (k + step + H // 2, H), (k + H // 2, H)], fill=a if i % 2 else b)
    else:
        s2 = step * 2
        for yy in range(0, H, s2):
            for xx in range(0, W, s2):
                if ((xx // s2) + (yy // s2)) % 2:
                    d.rectangle((xx, yy, xx + s2, yy + s2), fill=a)
                else:
                    d.rectangle((xx, yy, xx + s2, yy + s2), fill=b)
    return img


def _character(rng: random.Random, S: int = 1800):
    from PIL import Image, ImageDraw

    L = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)
    cx, cy = S // 2, int(S * 0.55)
    bw, bh = rng.randint(620, 980), rng.randint(700, 1100)
    hue = rng.random()
    body = _rgb(hue, rng.uniform(0.6, 1), rng.uniform(0.85, 1))
    belly = _rgb(hue + rng.uniform(-0.08, 0.08), 0.25, 1)
    ink, lw = (15, 15, 25), 26

    for side in (-1, 1):  # bras et jambes derrière le corps
        ax, ay = cx + side * bw // 2, cy - bh // 6
        ex, ey = ax + side * rng.randint(160, 330), ay + rng.randint(-320, 220)
        d.line([(ax, ay), (ex, ey)], fill=ink, width=58)
        d.ellipse((ex - 58, ey - 58, ex + 58, ey + 58), fill=body, outline=ink, width=lw)
        lx, ly = cx + side * bw // 4, cy + bh // 2 - 30
        fx, fy = lx + side * rng.randint(20, 150), ly + rng.randint(150, 280)
        d.line([(lx, ly), (fx, fy)], fill=ink, width=58)
        d.ellipse((fx - 95, fy - 40, fx + 95, fy + 55), fill=_rgb(hue + 0.5, 0.9, 0.95), outline=ink, width=lw)

    box = (cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2)
    if rng.choice(["ellipse", "rounded", "ellipse"]) == "ellipse":
        d.ellipse(box, fill=body, outline=ink, width=lw)
    else:
        d.rounded_rectangle(box, radius=rng.randint(140, 320), fill=body, outline=ink, width=lw)
    d.ellipse((cx - int(bw * 0.28), cy + int(bh * 0.05), cx + int(bw * 0.28), cy + int(bh * 0.42)), fill=belly)

    n = rng.choice([1, 2, 2, 2, 3, 4])
    er = rng.randint(75, 150) if n < 3 else rng.randint(55, 90)
    ey0 = cy - int(bh * 0.22)
    for i in range(n):
        x = int(cx + (i - (n - 1) / 2) * er * 2.3)
        y = ey0 + rng.randint(-40, 40)
        r = int(er * rng.uniform(0.8, 1.25))
        d.ellipse((x - r, y - r, x + r, y + r), fill="white", outline=ink, width=16)
        pr = int(r * rng.uniform(0.3, 0.5))
        ox, oy = int(rng.uniform(-r * 0.4, r * 0.4)), int(rng.uniform(-r * 0.4, r * 0.4))
        d.ellipse((x + ox - pr, y + oy - pr, x + ox + pr, y + oy + pr), fill=ink)

    my = cy + int(bh * 0.02)
    mw = rng.randint(200, max(260, int(bw * 0.6)))
    kind = rng.choice(["smile", "open", "teeth", "tongue"])
    if kind == "smile":
        d.arc((cx - mw // 2, my - 60, cx + mw // 2, my + 170), 0, 180, fill=ink, width=28)
    elif kind == "open":
        d.ellipse((cx - mw // 2, my, cx + mw // 2, my + mw // 2), fill=ink)
        d.ellipse((cx - mw // 4, my + mw // 4, cx + mw // 4, my + mw // 2 - 8), fill=(235, 90, 120))
    elif kind == "teeth":
        d.rectangle((cx - mw // 2, my, cx + mw // 2, my + 130), fill=ink)
        for k in range(6):
            tx = cx - mw // 2 + 14 + k * (mw - 28) // 6
            d.rectangle((tx, my + 8, tx + (mw - 28) // 6 - 8, my + 70), fill="white")
    else:
        d.arc((cx - mw // 2, my - 60, cx + mw // 2, my + 170), 0, 180, fill=ink, width=28)
        d.ellipse((cx - 60, my + 90, cx + 60, my + 260), fill=(235, 70, 100), outline=ink, width=14)

    top = cy - bh // 2
    acc = rng.choice(["hat", "antenna", "crown", "horns", "none"])
    ac = _rgb(hue + 0.33, 0.9, 1)
    if acc == "hat":
        d.polygon([(cx - 220, top + 30), (cx + 220, top + 30), (cx + 20, top - 330)], fill=ac, outline=ink)
    elif acc == "antenna":
        d.line([(cx, top + 20), (cx + rng.randint(-120, 120), top - 280)], fill=ink, width=26)
        d.ellipse((cx - 70, top - 380, cx + 70, top - 240), fill=ac, outline=ink, width=lw)
    elif acc == "crown":
        pts = [(cx - 260, top + 30), (cx - 260, top - 200), (cx - 130, top - 70), (cx, top - 260),
               (cx + 130, top - 70), (cx + 260, top - 200), (cx + 260, top + 30)]
        d.polygon(pts, fill=(255, 210, 40), outline=ink)
    elif acc == "horns":
        for side in (-1, 1):
            d.polygon([(cx + side * 120, top + 40), (cx + side * 300, top - 260), (cx + side * 330, top + 70)],
                      fill=ac, outline=ink)
    return L


def _procedural(cfg: Settings, idx: int, prompt: str, path: Path) -> None:
    from PIL import Image

    seed = int(hashlib.md5(prompt.encode()).hexdigest()[:8], 16)  # même prompt = même personnage
    W, H = CANVAS
    bg = _background(random.Random(seed + idx * 101), W, H).convert("RGBA")
    ch = _character(random.Random(seed)).resize((1500, 1500), Image.LANCZOS)
    bg.alpha_composite(ch, ((W - 1500) // 2, (H - 1500) // 2 - 60))
    bg.convert("RGB").save(path)


# ------------------------------------------------------------------ image IA (Pollinations, gratuit)
STYLE_SUFFIX = ("original surreal cartoon character, absurd, bold saturated colors, glossy 3D render, "
                "centered, vertical composition, no text, no logo, not an existing character")


def _ai_image(cfg: Settings, idx: int, prompt: str, path: Path) -> bool:
    from PIL import Image

    key = hashlib.md5(prompt.encode()).hexdigest()[:14]
    cache = cfg.cache_dir / "ai" / f"{key}.jpg"
    cache.parent.mkdir(parents=True, exist_ok=True)
    if not cache.exists():
        url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(f"{prompt}, {STYLE_SUFFIX}")
               + f"?width={WIDTH}&height={HEIGHT}&nologo=true&seed={int(key, 16) % 99991}")
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=120)
                if r.ok and r.headers.get("content-type", "").startswith("image"):
                    cache.write_bytes(r.content)
                    break
                log(f"image IA refusée (HTTP {r.status_code}), essai {attempt + 1}/3")
                time.sleep(4 * (attempt + 1))
            except requests.RequestException as e:
                log(f"image IA indisponible ({type(e).__name__}), essai {attempt + 1}/3")
                time.sleep(4 * (attempt + 1))
        if not cache.exists():
            return False
    Image.open(cache).convert("RGB").resize(CANVAS, Image.LANCZOS).save(path)
    return True


# ------------------------------------------------------------------ animation ffmpeg
def _animate(img: Path, frames: int, out: Path, idx: int, ai: bool) -> None:
    f1 = 2.0 + (idx % 3) * 0.55
    zoom = f"1.14+0.10*abs(sin(2*PI*on/{FPS}*{f1:.2f}))"
    jx, jy = f"22*sin(on*1.9+{idx})", f"22*cos(on*2.3+{idx * 2})"
    hue = f"h='{14 if ai else 45}*t+{idx * 55}':s='1.15+0.30*sin(2*PI*t*2)'"
    vf = (f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)+{jx}':y='ih/2-(ih/zoom/2)+{jy}':d=1:s={WIDTH}x{HEIGHT}:fps={FPS},"
          f"hue={hue},"
          "eq=brightness='0.16*lt(mod(n,21),2)':eval=frame,"
          "rgbashift=rh=5:bh=-5,setsar=1,format=yuv420p")
    ffmpeg(["-loop", "1", "-framerate", str(FPS), "-i", str(img), "-frames:v", str(frames),
            "-vf", vf, "-r", str(FPS), *X264, str(out)])


def clip(cfg: Settings, idx: int, scene: dict, frames: int, out: Path) -> str:
    png = out.with_suffix(".png")
    prompt = scene["visual_query"]
    src = "procedural"
    if cfg.image_provider == "pollinations" and not cfg.dry_run and _ai_image(cfg, idx, prompt, png):
        src = "ai"
    else:
        _procedural(cfg, idx, prompt, png)
    _animate(png, frames, out, idx, ai=(src == "ai"))
    return src


# ------------------------------------------------------------------ bruitages synthétiques
def _synth(kind: str, rng: random.Random) -> list[float]:
    if kind == "boom":
        n = int(0.9 * SR)
        return [1.3 * math.sin(2 * math.pi * (48 * t + 4 * (1 - math.exp(-10 * t)))) * math.exp(-4 * t)
                for t in (i / SR for i in range(n))]
    if kind == "bonk":
        n = int(0.35 * SR)
        return [0.9 * math.sin(2 * math.pi * (200 * t + 20 * (1 - math.exp(-25 * t)))) * math.exp(-14 * t)
                for t in (i / SR for i in range(n))]
    if kind == "ding":
        n = int(0.6 * SR)
        return [0.5 * (math.sin(2 * math.pi * 1568 * t) + 0.5 * math.sin(2 * math.pi * 2352 * t)) * math.exp(-6 * t)
                for t in (i / SR for i in range(n))]
    if kind == "whoosh":
        n, y, out = int(0.45 * SR), 0.0, []
        for i in range(n):
            t = i / n
            y += (0.05 + 0.5 * t) * (rng.uniform(-1, 1) - y)
            out.append(y * math.sin(math.pi * t) ** 2 * 1.8)
        return out
    return []


def make_sfx_track(scenes: list[dict], starts: list[float], total: float, out: Path) -> Path:
    rng = random.Random(7)
    n = int((total + 0.6) * SR)
    buf = [0.0] * n
    for i, (sc, t0) in enumerate(zip(scenes, starts)):
        kind = sc.get("sfx") or ("boom" if i == 0 else rng.choice(["whoosh", "bonk", "ding", "none", "none"]))
        if kind == "none":
            continue
        off = int(max(t0 - 0.02, 0) * SR)
        for j, v in enumerate(_synth(kind, rng)):
            if off + j >= n:
                break
            buf[off + j] += v
    pcm = array.array("h", (int(math.tanh(v) * 32767) for v in buf))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out
