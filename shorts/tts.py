"""Voix off + timings mot à mot. edge-tts (gratuit, sans clé) ou mock silencieux en --dry-run."""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .util import duration, ffmpeg, log


@dataclass
class Word:
    text: str
    start: float
    end: float


def _weights(tokens: list[str]) -> list[int]:
    out = []
    for t in tokens:
        n = len(t)
        if t.endswith((".", "!", "?", "…")):
            n += 4  # pause de fin de phrase
        elif t.endswith((",", ";", ":")):
            n += 2
        out.append(max(n, 1))
    return out


def _distribute(tokens: list[str], t0: float, t1: float) -> list[Word]:
    w = _weights(tokens)
    total, span, acc, out = sum(w), t1 - t0, 0, []
    for tok, wi in zip(tokens, w):
        s = t0 + span * acc / total
        acc += wi
        out.append(Word(tok, round(s, 3), round(t0 + span * acc / total, 3)))
    return out


def _align(tokens: list[str], bounds: list[tuple[float, float, str]], dur: float) -> list[Word]:
    if bounds and len(bounds) == len(tokens):
        return [Word(t, round(b[0], 3), round(b[1], 3)) for t, b in zip(tokens, bounds)]
    if bounds:  # découpage différent côté service : on répartit sur la plage parlée réelle
        return _distribute(tokens, bounds[0][0], bounds[-1][1])
    return _distribute(tokens, 0.05, max(dur - 0.1, 0.2))  # aucun timing fourni


async def _edge(text: str, voice: str, rate_pct: int, out: Path, pitch: str = "+0Hz") -> list[tuple[float, float, str]]:
    import edge_tts

    proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy") or None
    comm = edge_tts.Communicate(text, voice, rate=f"{rate_pct:+d}%", pitch=pitch, boundary="WordBoundary", proxy=proxy)
    audio, bounds = bytearray(), []
    async for ch in comm.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            start = ch["offset"] / 1e7  # unités de 100 ns
            bounds.append((start, start + ch["duration"] / 1e7, ch["text"]))
    if not audio:
        raise RuntimeError("edge-tts n'a renvoyé aucun audio (réseau/proxy ? voix inconnue ?)")
    out.write_bytes(bytes(audio))
    return bounds


def _once(cfg: Settings, tokens: list[str], text: str, out: Path, rate: int) -> tuple[list[Word], float]:
    if cfg.dry_run or cfg.tts_provider == "mock":
        dur = len(tokens) / cfg.words_per_second / (1 + rate / 100)
        ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{dur:.3f}",
                "-c:a", "libmp3lame", "-b:a", "48k", str(out)])
        return _align(tokens, [], duration(out)), duration(out)
    if cfg.tts_provider != "edge":
        raise RuntimeError(f"TTS_PROVIDER inconnu : {cfg.tts_provider}")
    bounds = asyncio.run(_edge(text, cfg.tts_voice, rate, out, cfg.tts_pitch))
    dur = duration(out)
    return _align(tokens, bounds, dur), dur


def synthesize(cfg: Settings, text: str, out: Path) -> tuple[list[Word], float, int]:
    """Synthétise la voix et ajuste la vitesse (jusqu'à 3 essais) pour viser la durée cible."""
    tokens = text.split()
    rate = cfg.tts_rate_pct
    best: tuple[list[Word], float, int] | None = None
    for attempt in range(3):
        words, dur = _once(cfg, tokens, text, out, rate)
        best = (words, dur, rate)
        log(f"voix : {dur:.1f}s à {rate:+d}% (cible {cfg.min_seconds}-{cfg.max_seconds}s)")
        if cfg.min_seconds <= dur <= cfg.max_seconds or attempt == 2:
            break
        new = round(((1 + rate / 100) * dur / cfg.target_seconds - 1) * 100)
        new = max(-20, min(35, new))
        if new == rate:
            break
        rate = new
    assert best is not None
    return best
