"""Veille : collecte de signaux de tendance (sources gratuites) puis choix d'un angle + hook par le LLM."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date

import requests

from .config import Settings
from .demo_data import DEMO_ANGLE
from .llm import structured
from .util import log

UA = {"User-Agent": "yt-shorts-pipeline/0.1 (automation personnelle)"}
TIMEOUT = 15
HT = {"ht": "https://trends.google.com/trending/rss"}


@dataclass
class TrendItem:
    source: str
    title: str
    url: str = ""
    score: float = 0.0
    context: str = ""


def _get(url: str, **kw) -> requests.Response:
    r = requests.get(url, headers=UA, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def _parse_traffic(raw: str) -> float:
    raw = raw.strip().rstrip("+").upper().replace(",", "")
    mult = 1
    if raw.endswith("K"):
        mult, raw = 1_000, raw[:-1]
    elif raw.endswith("M"):
        mult, raw = 1_000_000, raw[:-1]
    try:
        return float(raw) * mult
    except ValueError:
        return 0.0


def google_trends(cfg: Settings) -> list[TrendItem]:
    root = ET.fromstring(_get(f"https://trends.google.com/trending/rss?geo={cfg.region}").content)
    out = []
    for it in root.iter("item"):
        news = it.findall("ht:news_item", HT)
        titles = [(n.findtext("ht:news_item_title", namespaces=HT) or "").strip() for n in news]
        url = (news[0].findtext("ht:news_item_url", namespaces=HT) if news else "") or ""
        out.append(TrendItem(
            "google_trends", (it.findtext("title") or "").strip(), url,
            _parse_traffic(it.findtext("ht:approx_traffic", namespaces=HT) or ""),
            " | ".join(t for t in titles[:3] if t),
        ))
    return out


def google_news(cfg: Settings) -> list[TrendItem]:
    out = []
    for q in cfg.news_queries:
        params = {"q": f"{q} when:2d", "hl": cfg.language, "gl": cfg.region,
                  "ceid": f"{cfg.region}:{cfg.language}"}
        root = ET.fromstring(_get("https://news.google.com/rss/search", params=params).content)
        for i, it in enumerate(list(root.iter("item"))[:12]):
            out.append(TrendItem(
                "google_news", (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip(),
                100 - i, f"requête « {q} » ; source : {(it.findtext('source') or '').strip()}",
            ))
    return out


def hackernews(cfg: Settings) -> list[TrendItem]:
    base = "https://hacker-news.firebaseio.com/v0"
    ids = _get(f"{base}/topstories.json").json()[:30]

    def fetch(i: int):
        try:
            return _get(f"{base}/item/{i}.json").json()
        except Exception:
            return None

    with ThreadPoolExecutor(8) as ex:
        items = [x for x in ex.map(fetch, ids) if x and x.get("title")]
    return [TrendItem("hackernews", x["title"], x.get("url", ""), x.get("score", 0),
                      f"{x.get('descendants', 0)} commentaires") for x in items]


def reddit(cfg: Settings) -> list[TrendItem]:
    out = []
    for sub in cfg.reddit_subs:
        data = _get(f"https://www.reddit.com/r/{sub}/top.json", params={"t": "day", "limit": 10}).json()
        for ch in data["data"]["children"]:
            d = ch["data"]
            out.append(TrendItem("reddit", d["title"], "https://reddit.com" + d["permalink"],
                                 d.get("score", 0), f"r/{sub}"))
    return out


def youtube_popular(cfg: Settings) -> list[TrendItem]:
    if not cfg.youtube_api_key:
        return []
    params = {"part": "snippet,statistics", "chart": "mostPopular", "regionCode": cfg.region,
              "videoCategoryId": cfg.youtube_trends_category, "maxResults": 15, "key": cfg.youtube_api_key}
    data = _get("https://www.googleapis.com/youtube/v3/videos", params=params).json()
    return [TrendItem("youtube", v["snippet"]["title"], f"https://youtu.be/{v['id']}",
                      float(v.get("statistics", {}).get("viewCount", 0)), v["snippet"].get("channelTitle", ""))
            for v in data.get("items", [])]


SOURCES = {
    "google_trends": google_trends, "google_news": google_news, "hackernews": hackernews,
    "reddit": reddit, "youtube": youtube_popular,
}


def collect(cfg: Settings) -> list[TrendItem]:
    items: list[TrendItem] = []
    for name in cfg.trend_sources:
        fn = SOURCES.get(name)
        if not fn:
            log(f"source inconnue ignorée : {name}")
            continue
        try:
            got = fn(cfg)
            log(f"veille {name} : {len(got)} signaux")
            items += got
        except Exception as e:  # une source en panne ne doit pas bloquer le pipeline
            log(f"veille {name} indisponible ({type(e).__name__}: {e})")
    seen, unique = set(), []
    for it in items:
        k = it.title.lower()
        if it.title and k not in seen:
            seen.add(k)
            unique.append(it)
    return unique


ANGLE_SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string", "description": "Sujet choisi, en une phrase courte."},
        "angle": {"type": "string", "description": "Angle éditorial précis : ce que la vidéo apporte ou révèle."},
        "hook": {"type": "string", "description": "Phrase d'accroche parlée, 8 mots maximum (≈ 2 secondes)."},
        "why_viral": {"type": "string"},
        "key_facts": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 8,
                      "description": "Faits utilisables dans le script, issus des signaux ou solidement établis."},
        "verification_needed": {"type": "array", "items": {"type": "string"},
                                "description": "Affirmations incertaines à vérifier par un humain avant publication."},
        "source_urls": {"type": "array", "items": {"type": "string"}},
        "evergreen": {"type": "boolean", "description": "true si aucun signal du jour n'est pertinent pour la niche."},
    },
    "required": ["topic", "angle", "hook", "why_viral", "key_facts", "verification_needed", "source_urls", "evergreen"],
}


def pick_angle(cfg: Settings, items: list[TrendItem], recent: list[str]) -> dict:
    if cfg.dry_run:
        return dict(DEMO_ANGLE)

    lines = []
    for src in dict.fromkeys(i.source for i in items):
        group = sorted((i for i in items if i.source == src), key=lambda i: -i.score)[:20]
        for it in group:
            ctx = f" — {it.context}" if it.context else ""
            lines.append(f"({src}) {it.title}{ctx} <{it.url}>")
    signals = "\n".join(f"[{n + 1}] {l}" for n, l in enumerate(lines))

    system = (
        f"Tu es stratège de contenu YouTube Shorts dans la niche : {cfg.niche}. "
        f"Langue du contenu : {cfg.language}. Date du jour : {date.today().isoformat()}.\n"
        "À partir de signaux de tendance bruts, choisis UN sujet pertinent pour la niche, à fort potentiel "
        "viral sur 24-72 h, puis définis l'angle et le hook.\n"
        "Règles :\n"
        "- Ignore les signaux hors niche ; ne force jamais un lien artificiel. Si rien ne convient, "
        "propose un sujet evergreen fort (evergreen=true).\n"
        "- N'invente aucun fait, chiffre ou citation. key_facts = uniquement des éléments présents dans les "
        "signaux ou des connaissances solides ; tout le reste va dans verification_needed.\n"
        "- Évite : personnes privées, diffamation, conseils santé/finance présentés comme garantis, "
        "désinformation, deuil/tragédies, contenu sexuel ou haineux.\n"
        "- hook : 8 mots maximum, prononçable en 2 secondes, crée de la tension (curiosité, contradiction, "
        "bénéfice concret, danger) sans mentir ni promettre ce que la vidéo ne livre pas.\n"
        "- Évite les sujets déjà traités."
    )
    if cfg.style == "brainrot":
        system = (
            f"Tu inventes des concepts de YouTube Shorts « brainrot » en {cfg.language} : univers absurde, "
            f"personnages originaux. Date du jour : {date.today().isoformat()}.\n"
            "Prends un mot ou un thème tendance des signaux comme simple matière première (jamais de personne "
            "réelle, de drame ni de sujet sensible) et invente un récit délirant autour. "
            "topic = le concept, angle = la progression absurde, hook = phrase choc de 8 mots max, "
            "key_facts = 3 à 8 péripéties absurdes dans l'ordre. N'imite aucun personnage ni mème existant. "
            "Évite les concepts déjà traités."
        )
    user = (
        "Sujets déjà traités récemment (à éviter) :\n- " + "\n- ".join(recent or ["(aucun)"]) +
        f"\n\nSignaux du jour :\n{signals or '(aucun signal disponible : propose un sujet evergreen)'}"
    )
    return structured(cfg, system, user, ANGLE_SCHEMA, "choisir_angle")


def forced_topic(topic: str) -> list[TrendItem]:
    return [TrendItem("manuel", topic, score=100, context="sujet imposé par l'utilisateur")]


def to_dicts(items: list[TrendItem]) -> list[dict]:
    return [asdict(i) for i in items]
