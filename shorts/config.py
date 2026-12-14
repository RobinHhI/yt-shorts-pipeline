from __future__ import annotations

import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

WIDTH, HEIGHT, FPS = 1080, 1920, 30


def _s(name: str, default: str = "") -> str:
    v = os.getenv(name)
    return v.strip() if v and v.strip() else default


def _i(name: str, default: int) -> int:
    return int(_s(name, str(default)))


def _f(name: str, default: float) -> float:
    return float(_s(name, str(default)))


def _b(name: str, default: bool) -> bool:
    return _s(name, str(default)).lower() in {"1", "true", "yes", "oui", "on"}


def _list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in _s(name, default).split(",") if x.strip()]


def _slots(name: str, default: str) -> list[tuple[int, int]]:
    out = []
    for raw in _list(name, default):
        h, m = raw.split(":")
        out.append((int(h), int(m)))
    return sorted(out)


def _path(name: str, default: str) -> Path:
    p = Path(_s(name, default)).expanduser()
    return p if p.is_absolute() else ROOT / p


def _rate_pct(raw: str) -> int:
    return int(raw.replace("%", "").replace("+", "").strip() or 0)


@dataclass(frozen=True)
class Settings:
    root: Path
    runs_dir: Path
    state_dir: Path
    cache_dir: Path
    dry_run: bool
    # LLM
    anthropic_api_key: str
    anthropic_model: str
    # niche / veille
    niche: str
    language: str
    region: str
    news_queries: list[str]
    trend_sources: list[str]
    reddit_subs: list[str]
    youtube_api_key: str
    youtube_trends_category: str
    # script
    min_seconds: int
    max_seconds: int
    words_per_second: float
    affiliate_url: str
    cta_text: str
    ai_disclosure_line: str
    # voix
    tts_provider: str
    tts_voice: str
    tts_rate_pct: int
    tts_pitch: str
    # visuels / montage
    pexels_api_key: str
    music_dir: str
    subtitle_font: str
    fonts_dir: str
    font_path: str
    style: str
    image_provider: str
    sfx: bool
    # publication
    timezone: str
    slots_weekday: list[tuple[int, int]]
    slots_weekend: list[tuple[int, int]]
    min_lead_minutes: int
    slot_jitter_minutes: int
    yt_client_secrets: Path
    yt_token_file: Path
    yt_token_json: str
    history_from_youtube: bool
    yt_category_id: str
    yt_contains_synthetic: bool
    yt_made_for_kids: bool
    yt_notify: bool

    @property
    def target_seconds(self) -> float:
        return (self.min_seconds + self.max_seconds) / 2

    def with_dry_run(self) -> "Settings":
        return replace(self, dry_run=True)


def load() -> Settings:
    default_font = "Arial" if sys.platform.startswith(("win", "darwin")) else "DejaVu Sans"
    niche = _s("NICHE", "Intelligence artificielle et productivité : astuces, outils, actualités")
    style = _s("STYLE", "educatif").lower()
    brainrot = style == "brainrot"
    science = style == "science"
    return Settings(
        root=ROOT,
        runs_dir=_path("RUNS_DIR", "runs"),
        state_dir=_path("STATE_DIR", "state"),
        cache_dir=_path("CACHE_DIR", "cache"),
        dry_run=False,
        anthropic_api_key=_s("ANTHROPIC_API_KEY"),
        anthropic_model=_s("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
        niche=niche,
        language=_s("LANGUAGE", "fr"),
        region=_s("REGION", "FR").upper(),
        news_queries=_list("NEWS_QUERIES") or [niche.split(":")[0].strip()],
        trend_sources=_list("TREND_SOURCES", "google_trends,google_news,hackernews"),
        reddit_subs=_list("REDDIT_SUBS", "technology,artificial"),
        youtube_api_key=_s("YOUTUBE_API_KEY"),
        youtube_trends_category=_s("YOUTUBE_TRENDS_CATEGORY_ID", "28"),
        min_seconds=_i("MIN_SECONDS", 25 if science else 30 if brainrot else 45),
        max_seconds=_i("MAX_SECONDS", 45 if brainrot else 50 if science else 55),
        words_per_second=_f("WORDS_PER_SECOND", 2.6 if brainrot else 2.4),
        affiliate_url=_s("AFFILIATE_URL"),
        cta_text=_s("CTA_TEXT", "Le lien est en description."),
        ai_disclosure_line=_s("AI_DISCLOSURE_LINE", "Voix off générée par synthèse vocale (IA)."),
        tts_provider=_s("TTS_PROVIDER", "edge"),
        tts_voice=_s("TTS_VOICE", "fr-FR-VivienneMultilingualNeural"),
        tts_pitch=_s("TTS_PITCH", "+0Hz"),
        tts_rate_pct=_rate_pct(_s("TTS_RATE", "+10%" if brainrot else "+0%")),
        pexels_api_key=_s("PEXELS_API_KEY"),
        music_dir=_s("MUSIC_DIR"),
        subtitle_font=_s("SUBTITLE_FONT", default_font),
        fonts_dir=_s("FONTS_DIR"),
        font_path=_s("FONT_PATH"),
        style=style,
        image_provider=_s("IMAGE_PROVIDER", "pollinations" if brainrot else "pexels").lower(),
        sfx=_b("SFX", brainrot),
        timezone=_s("TIMEZONE", "Europe/Paris"),
        slots_weekday=_slots("PUBLISH_SLOTS_WEEKDAY", "17:30,19:00"),
        slots_weekend=_slots("PUBLISH_SLOTS_WEEKEND", "11:00,18:00"),
        min_lead_minutes=_i("MIN_LEAD_MINUTES", 60),
        slot_jitter_minutes=_i("SLOT_JITTER_MINUTES", 7),
        yt_client_secrets=_path("YT_CLIENT_SECRETS_FILE", "client_secret.json"),
        yt_token_file=_path("YT_TOKEN_FILE", "token.json"),
        yt_token_json=_s("YT_TOKEN_JSON"),
        history_from_youtube=_b("HISTORY_FROM_YOUTUBE", False),
        yt_category_id=_s("YT_CATEGORY_ID", "28"),
        yt_contains_synthetic=_b("YT_CONTAINS_SYNTHETIC_MEDIA", False),
        yt_made_for_kids=_b("YT_MADE_FOR_KIDS", False),
        yt_notify=_b("YT_NOTIFY_SUBSCRIBERS", False),
    )
