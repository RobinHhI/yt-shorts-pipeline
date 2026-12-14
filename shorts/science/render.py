"""Rendu d'un Short « science » : scène animée calée sur la voix + sous-titres + audio."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np

from ..config import Settings
from ..subtitles import build_ass
from ..util import log
from . import common
from .common import FPS, H, W
from .scenes import SCENES


def _norm(s: str) -> str:
    return re.sub(r"[^\w]+", "", s.lower())


def build_warp(words, anchor_words: list[str], anchor_u: list[float], total: float) -> tuple[list[float], list[float]]:
    kt, ku = [0.0], [0.0]
    i0 = 0
    for aw, au in zip(anchor_words, anchor_u):
        target = _norm(aw)
        for i in range(i0, len(words)):
            if _norm(words[i].text).startswith(target) and words[i].start > kt[-1] + 0.2 and au > ku[-1]:
                kt.append(float(words[i].start)); ku.append(float(au)); i0 = i + 1
                break
        else:
            log(f"ancre « {aw} » introuvable dans la narration : ignorée")
    kt.append(total); ku.append(1.0)
    return kt, ku


def render(cfg: Settings, run: Path, script: dict, words, voice: Path, voice_dur: float) -> Path:
    from ..video import _pick_music
    sci = script["science"]
    cls = SCENES.get(sci["scene"])
    if cls is None:
        raise RuntimeError(f"Scène inconnue : {sci['scene']} (disponibles : {', '.join(SCENES)})")
    common.FONT_PATH = cfg.font_path
    total = voice_dur + 0.8
    scene = cls(sci.get("params"), total)
    kt, ku = build_warp(words, sci.get("anchors", []), scene.anchor_u, total)
    log(f"scène {cls.name} : {len(kt) - 2} ancre(s) calée(s) sur la voix")

    bg = common.draw_header(common.background(), sci.get("title") or script["title"].replace(" #Shorts", ""),
                            sci.get("subtitle", ""))
    (run / "subs.ass").write_text(build_ass(cfg, words, "", total), encoding="utf-8")

    music = _pick_music(cfg, run.name)
    ass = "ass=subs.ass" + (f":fontsdir={cfg.fonts_dir}" if cfg.fonts_dir else "")
    stereo = "aformat=sample_rates=44100:channel_layouts=stereo"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", voice.name]
    chain = f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,{stereo},apad[v]"
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        chain += (f";[2:a]{stereo},volume=0.12,afade=t=in:d=1,afade=t=out:st={max(total - 1.5, 0):.2f}:d=1.5[m];"
                  "[v][m]amix=inputs=2:duration=first:dropout_transition=0,volume=2,alimiter=limit=0.95[a]")
    else:
        chain = chain[:-3] + "[a]"
    cmd += ["-filter_complex", f"[0:v]{ass}[vout];{chain}", "-map", "[vout]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", "short.mp4"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=run)
    try:
        for fr in range(int(total * FPS)):
            t = fr / FPS
            u = float(np.interp(t, kt, ku))
            proc.stdin.write(scene.render(bg, u, t).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg a échoué pendant le rendu de la scène")
    final = run / "short.mp4"
    log(f"vidéo science : {W}x{H}, {total:.1f}s -> {final}")
    return final
