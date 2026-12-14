"""Sous-titres dynamiques ASS : blocs de 1-3 mots en gros, mot actif surligné, + hook incrusté 2,5 s."""
from __future__ import annotations

import re

from .config import HEIGHT, WIDTH, Settings
from .tts import Word

GOLD = r"\c&H00D7FF&"      # ASS = BGR : or
CYCLE = [r"\c&H00D7FF&", r"\c&HFFFF00&", r"\c&HC800FF&", r"\c&H00FF00&", r"\c&H0080FF&"]  # or, cyan, rose, vert, orange
WHITE = r"\c&HFFFFFF&"
SUB_Y = 1250               # sous la zone centrale, au-dessus de l'interface Shorts (boutons / titre)
STRONG_END = (".", "!", "?", "…", ":", ";")


def _ts(t: float) -> str:
    t = max(t, 0.0)
    cs = int(round(t * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _esc(text: str) -> str:
    return re.sub(r"[{}\\]", "", text).replace("\n", " ").upper()


def _chunks(words: list[Word], max_words: int = 3, max_chars: int = 16) -> list[list[int]]:
    chunks: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        if cur and (len(cur) >= max_words or len(" ".join(words[j].text for j in cur + [i])) > max_chars):
            chunks.append(cur)
            cur = []
        cur.append(i)
        if w.text.endswith(STRONG_END) or w.text.endswith(","):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def build_ass(cfg: Settings, words: list[Word], hook: str, total: float) -> str:
    font = cfg.subtitle_font
    br = cfg.style == "brainrot"
    sub_size, sub_y, outline = (112, 1050, 11) if br else (88, SUB_Y, 8)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},{sub_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{outline},3,5,60,60,0,1
Style: Hook,{font},80,&H00FFFFFF,&H00FFFFFF,&H002020E0,&H00000000,-1,0,0,0,100,100,0,0,3,22,0,8,80,80,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if hook:
        lines.append(
            f"Dialogue: 1,{_ts(0.0)},{_ts(min(2.5, total))},Hook,,0,0,0,,"
            r"{\fad(80,250)\fscx70\fscy70\t(0,180,\fscx100\fscy100)}" + _esc(hook)
        )

    n = len(words)
    for ci, chunk in enumerate(_chunks(words, *((2, 12) if br else (3, 16)))):
        for pos, wi in enumerate(chunk):
            w = words[wi]
            start = w.start
            nxt = words[wi + 1].start if wi + 1 < n else None
            end = nxt if (nxt is not None and nxt - w.end < 0.35) else w.end + 0.08
            end = max(end, start + 0.06)
            parts = []
            for j in chunk:
                tok = _esc(words[j].text)
                if j == wi:
                    parts.append("{" + (CYCLE[ci % len(CYCLE)] if br else GOLD) + (r"\fscx130\fscy130}" if br else r"\fscx115\fscy115}") + tok + "{" + WHITE + r"\fscx100\fscy100}")
                else:
                    parts.append(tok)
            text = r"{\an5\pos(" + f"{WIDTH // 2},{sub_y}" + ")}" + " ".join(parts)
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Sub,,0,0,0,,{text}")
    return header + "\n".join(lines) + "\n"
