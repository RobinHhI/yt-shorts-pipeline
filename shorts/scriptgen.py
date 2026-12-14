"""Script de 45-55 s (par scènes) + métadonnées YouTube (titre SEO #Shorts, description, tags)."""
from __future__ import annotations

import json
import re

from .config import Settings
from .demo_data import DEMO_SCRIPT
from .llm import structured
from .util import log

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Titre SEO, 70 caractères max, sans #Shorts (ajouté par le code)."},
        "hook": {"type": "string", "description": "Accroche parlée, 8 mots max ; reprise telle quelle au début de la scène 1."},
        "scenes": {
            "type": "array", "minItems": 7, "maxItems": 12,
            "items": {
                "type": "object",
                "properties": {
                    "narration": {"type": "string", "description": "Texte parlé de la scène (1-2 phrases courtes)."},
                    "visual_query": {"type": "string", "description": "2-4 mots-clés EN ANGLAIS, concrets et filmables, pour une banque de vidéos libres."},
                    "on_screen_text": {"type": "string", "description": "3 mots max, mot-clé de la scène."},
                },
                "required": ["narration", "visual_query", "on_screen_text"],
            },
        },
        "description": {"type": "string", "description": "2-3 phrases (350 caractères max), mot-clé principal dès la 1re phrase, sans hashtags ni lien."},
        "tags": {"type": "array", "items": {"type": "string"}, "minItems": 8, "maxItems": 15},
        "hashtags": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3,
                     "description": "Sans le #, hors Shorts."},
    },
    "required": ["title", "hook", "scenes", "description", "tags", "hashtags"],
}


def _norm(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def _word_count(scenes: list[dict]) -> int:
    return len(" ".join(s["narration"] for s in scenes).split())


def _word_bounds(cfg: Settings) -> tuple[int, int]:
    return round((cfg.min_seconds + 1) * cfg.words_per_second), round((cfg.max_seconds - 1) * cfg.words_per_second)


def generate(cfg: Settings, angle: dict) -> dict:
    if cfg.dry_run:
        raw = json.loads(json.dumps(DEMO_SCRIPT))
        return finalize(cfg, raw, angle)

    lo, hi = _word_bounds(cfg)
    if cfg.affiliate_url:
        cta = (f"La dernière scène est un appel à l'action qui dit oralement : « {cfg.cta_text} » "
               "et invite aussi à s'abonner.")
    else:
        cta = "La dernière scène est un appel à l'action : inviter à s'abonner et à commenter."

    system = (
        f"Tu écris des scripts de YouTube Shorts verticaux en {cfg.language}, voix off unique, "
        f"niche : {cfg.niche}.\n"
        f"Durée visée : {cfg.min_seconds}-{cfg.max_seconds} secondes, soit {lo} à {hi} mots au total "
        "(hook et appel à l'action compris).\n"
        "Rythme : phrases courtes (12 mots max), une idée par phrase, tutoiement, verbes d'action, "
        "aucune formule d'intro (« salut », « bienvenue »), une relance ou révélation toutes les ~8 secondes, "
        "boucle de curiosité maintenue jusqu'à la fin.\n"
        "Le hook (8 mots max) ouvre la scène 1 : il doit capter dans les 2 premières secondes.\n"
        "8 à 12 scènes de 1-2 phrases chacune. " + cta + "\n"
        "Visuels : visual_query en anglais, 2-4 mots concrets et filmables ; pas de marques, pas de "
        "personnalités, pas de concepts abstraits.\n"
        "Faits : utilise uniquement key_facts fournis ; aucun chiffre ni citation inventés ; "
        "si un point est incertain, formule avec prudence ou omets-le.\n"
        "Texte parlé : pas d'emoji, pas de markdown, ponctuation soignée pour la prosodie.\n"
        "Titre : accrocheur, mot-clé principal en début, honnête vis-à-vis du contenu."
    )
    base_user = "Sujet retenu :\n" + json.dumps(angle, ensure_ascii=False, indent=2)

    feedback = ""
    raw: dict = {}
    for attempt in range(1, 4):
        raw = structured(cfg, system, base_user + feedback, SCRIPT_SCHEMA, "ecrire_script", max_tokens=5000)
        n = _word_count(raw["scenes"])
        if lo * 0.92 <= n <= hi * 1.08:
            break
        log(f"script de {n} mots hors cible ({lo}-{hi}), nouvelle tentative {attempt}/3")
        feedback = (f"\n\nATTENTION : ta version précédente faisait {n} mots. "
                    f"Réécris-la pour viser {lo}-{hi} mots au total.")
    return finalize(cfg, raw, angle)


def _clean(text: str) -> str:
    return re.sub(r"[<>]", "", text).strip()


def _build_title(title: str) -> str:
    base = _clean(re.sub(r"#shorts", "", title, flags=re.I)).strip(" -|:")
    suffix = " #Shorts"
    if len(base) + len(suffix) > 100:
        base = base[: 100 - len(suffix)].rsplit(" ", 1)[0]
    return base + suffix


def _build_tags(tags: list[str]) -> list[str]:
    out, total = [], 0
    for t in tags:
        t = _clean(t).lstrip("#")
        if not t or t.lower() in {x.lower() for x in out}:
            continue
        cost = len(t) + (2 if " " in t else 0) + 1  # guillemets implicites + virgule
        if total + cost > 450:  # marge sous la limite de 500 caractères
            break
        out.append(t)
        total += cost
    return out


def _build_description(cfg: Settings, body: str, hashtags: list[str]) -> str:
    parts = [_clean(body)]
    if cfg.affiliate_url:
        parts.append(f"{cfg.cta_text}\n{cfg.affiliate_url}\n"
                     "(Lien affilié : je peux percevoir une commission, sans surcoût pour toi.)")
    if cfg.ai_disclosure_line:
        parts.append(cfg.ai_disclosure_line)
    tags = ["Shorts"] + [h.lstrip("#").replace(" ", "") for h in hashtags if h.lstrip("#").lower() != "shorts"]
    parts.append(" ".join("#" + t for t in tags[:4]))
    return "\n\n".join(p for p in parts if p)[:4900]


def finalize(cfg: Settings, raw: dict, angle: dict) -> dict:
    scenes = [
        {"narration": " ".join(s["narration"].split()),
         "visual_query": s["visual_query"].strip(),
         "on_screen_text": (s.get("on_screen_text") or "").strip()}
        for s in raw["scenes"] if s["narration"].strip()
    ]
    hook = " ".join(raw["hook"].split())
    if not _norm(scenes[0]["narration"]).startswith(_norm(hook)):
        scenes[0]["narration"] = f"{hook} {scenes[0]['narration']}"
    if len(hook.split()) > 9:
        log(f"hook long ({len(hook.split())} mots) : risque de dépasser 2 s")

    narration = " ".join(s["narration"] for s in scenes)
    return {
        "topic": angle["topic"],
        "title": _build_title(raw["title"]),
        "hook": hook,
        "scenes": scenes,
        "narration": narration,
        "word_count": len(narration.split()),
        "description": _build_description(cfg, raw["description"], raw.get("hashtags", [])),
        "tags": _build_tags(raw["tags"]),
        "verification_needed": angle.get("verification_needed", []),
        "source_urls": angle.get("source_urls", []),
    }
