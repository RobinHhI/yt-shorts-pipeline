"""Montage final : scènes alignées sur la voix, sous-titres incrustés, 1080x1920, H.264/AAC."""
from __future__ import annotations

import random
from pathlib import Path

from .config import FPS, HEIGHT, WIDTH, Settings
from .subtitles import build_ass
from .tts import Word
from .util import ffmpeg, log, probe
from . import brainrot
from .visuals import make_clip

AUDIO_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def scene_frames(scenes: list[dict], words: list[Word], voice_dur: float) -> list[int]:
    """Nombre d'images par scène, calé sur le début du premier mot de chaque scène (sans dérive cumulée)."""
    counts = [len(s["narration"].split()) for s in scenes]
    if sum(counts) != len(words):
        raise RuntimeError(f"Désalignement script/voix : {sum(counts)} mots vs {len(words)} timings")
    bounds, idx = [0.0], 0
    for c in counts[:-1]:
        idx += c
        bounds.append(max(bounds[-1] + 1.0, words[idx].start - 0.10))  # coupe un peu avant la parole
    bounds.append(voice_dur + 0.5)  # courte queue silencieuse
    cum = [round(b * FPS) for b in bounds]
    return [max(cum[i + 1] - cum[i], 1) for i in range(len(scenes))]


def _pick_music(cfg: Settings, seed: str) -> Path | None:
    if not cfg.music_dir:
        return None
    files = sorted(p for p in Path(cfg.music_dir).expanduser().glob("*") if p.suffix.lower() in AUDIO_EXT)
    return random.Random(seed).choice(files) if files else None


def build(cfg: Settings, run: Path, script: dict, words: list[Word], voice: Path, voice_dur: float) -> Path:
    if cfg.style == "science":
        from .science import render
        return render(cfg, run, script, words, voice, voice_dur)
    scenes = script["scenes"]
    frames = scene_frames(scenes, words, voice_dur)
    total_frames = sum(frames)
    total = total_frames / FPS

    # 1) un clip normalisé par scène
    clips_dir = run / "clips"
    clips_dir.mkdir(exist_ok=True)
    used: set[int] = set()
    names = []
    for i, (scene, n) in enumerate(zip(scenes, frames)):
        out = clips_dir / f"scene_{i + 1:02d}.mp4"
        src = make_clip(cfg, i, scene, n, out, used)
        log(f"scène {i + 1}/{len(scenes)} : {n / FPS:.1f}s ({src})")
        names.append(out.name)

    # 2) concaténation sans réencodage (paramètres identiques)
    (clips_dir / "list.txt").write_text("".join(f"file '{n}'\n" for n in names), encoding="utf-8")
    ffmpeg(["-f", "concat", "-safe", "0", "-i", "clips/list.txt", "-c", "copy", "silent.mp4"], cwd=run)

    # 3) sous-titres
    (run / "subs.ass").write_text(build_ass(cfg, words, script["hook"], total), encoding="utf-8")

    # 4) passe finale : voix normalisée (+ musique en fond) + sous-titres brûlés
    music = _pick_music(cfg, run.name)
    ass = "ass=subs.ass" + (f":fontsdir={cfg.fonts_dir}" if cfg.fonts_dir else "")
    stereo = "aformat=sample_rates=44100:channel_layouts=stereo"
    inputs = ["-i", "silent.mp4", "-i", voice.name]
    chains = [f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,{stereo},apad[v]"]
    mix, n_in = ["[v]"], 2
    if cfg.style == "brainrot" and cfg.sfx:
        starts = [sum(frames[:i]) / FPS for i in range(len(frames))]
        brainrot.make_sfx_track(scenes, starts, total, run / "sfx.wav")
        inputs += ["-i", "sfx.wav"]
        chains.append(f"[{n_in}:a]{stereo},volume=0.7,apad[x]")
        mix.append("[x]")
        n_in += 1
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fade_out = max(total - 1.5, 0)
        chains.append(f"[{n_in}:a]{stereo},volume=0.12,afade=t=in:d=1,afade=t=out:st={fade_out:.2f}:d=1.5[m]")
        mix.append("[m]")
    if len(mix) == 1:
        chains[0] = chains[0][:-3] + "[a]"
    else:
        chains.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:dropout_transition=0,"
                      f"volume={len(mix)},alimiter=limit=0.95[a]")
    audio = ";".join(chains)
    ffmpeg([*inputs, "-filter_complex", f"[0:v]{ass}[vout];{audio}",
            "-map", "[vout]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "24" if cfg.style == "brainrot" else "19",
            "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", "short.mp4"], cwd=run)

    final = run / "short.mp4"
    info = probe(final)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    dur = float(info["format"]["duration"])
    if (v["width"], v["height"]) != (WIDTH, HEIGHT):
        raise RuntimeError(f"Format inattendu : {v['width']}x{v['height']}")
    log(f"vidéo : {WIDTH}x{HEIGHT}, {dur:.1f}s -> {final}")
    return final
