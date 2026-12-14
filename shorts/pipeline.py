"""Orchestration des étapes. Chaque étape lit/écrit des fichiers dans runs/<date>_<slug>/."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from . import scheduler, scriptgen, state, trends, tts, video, youtube
from .config import Settings
from .util import log, read_json, slugify, write_json


# --------------------------------------------------------------------------- dossiers de run
def new_run(cfg: Settings, slug: str) -> Path:
    run = cfg.runs_dir / f"{datetime.now():%Y%m%d-%H%M%S}_{slugify(slug)}"
    run.mkdir(parents=True, exist_ok=True)
    return run


def latest_run(cfg: Settings) -> Path:
    runs = sorted(p for p in cfg.runs_dir.glob("*") if p.is_dir()) if cfg.runs_dir.exists() else []
    if not runs:
        raise RuntimeError("Aucun run trouvé : lancer d'abord `python main.py trends`.")
    return runs[-1]


# --------------------------------------------------------------------------- étapes
def stage_trends(cfg: Settings, topic: str | None = None) -> Path:
    if topic:
        items = trends.forced_topic(topic)
    elif cfg.dry_run:
        items = []
    else:
        items = trends.collect(cfg)
    recent = state.recent_topics(cfg)
    if cfg.history_from_youtube and not cfg.dry_run:
        try:
            recent += youtube.channel_context(cfg)[0]
        except Exception as e:
            log(f"historique YouTube indisponible ({type(e).__name__}: {e})")
    angle = trends.pick_angle(cfg, items, recent)
    run = new_run(cfg, angle["topic"])
    write_json(run / "trend.json", {"signals": trends.to_dicts(items[:80]), "angle": angle})
    log(f"sujet : {angle['topic']}")
    log(f"hook  : {angle['hook']}")
    return run


def stage_signals(cfg: Settings) -> dict:
    """Collecte les tendances du jour SANS LLM (le « cerveau » est alors Claude, qui lit ce fichier)."""
    items = trends.collect(cfg)
    recent = state.recent_topics(cfg)
    if cfg.history_from_youtube:
        try:
            recent += youtube.channel_context(cfg)[0]
        except Exception as e:
            log(f"historique YouTube indisponible ({type(e).__name__}: {e})")
    top = sorted(items, key=lambda i: (i.source, -i.score))
    return {"today": date.today().isoformat(), "niche": cfg.niche, "language": cfg.language,
            "target_seconds": [cfg.min_seconds, cfg.max_seconds],
            "target_words": [round((cfg.min_seconds + 1) * cfg.words_per_second),
                             round((cfg.max_seconds - 1) * cfg.words_per_second)],
            "recent_titles": recent, "signals": trends.to_dicts(top[:80])}


def stage_ingest(cfg: Settings, path: Path) -> Path:
    """Importe un angle + script déjà écrits (JSON) : validation, métadonnées, nouveau dossier de run."""
    data = read_json(path)
    angle, raw = data["angle"], data["script"]
    script = scriptgen.finalize(cfg, raw, angle)
    lo, hi = round((cfg.min_seconds + 1) * cfg.words_per_second), round((cfg.max_seconds - 1) * cfg.words_per_second)
    n = script["word_count"]
    if not lo * 0.92 <= n <= hi * 1.08:
        log(f"ATTENTION : {n} mots, cible {lo}-{hi} (la vitesse de voix sera ajustée si possible)")
    run = new_run(cfg, angle["topic"])
    write_json(run / "trend.json", {"signals": [], "angle": angle})
    write_json(run / "script.json", script)
    if not cfg.dry_run:
        state.add_topic(cfg, script["topic"], script["title"])
    log(f"script importé : {script['title']} ({n} mots)")
    for claim in script["verification_needed"]:
        log(f"À VÉRIFIER avant publication : {claim}")
    return run


def stage_script(cfg: Settings, run: Path) -> dict:
    trend = read_json(run / "trend.json")
    script = scriptgen.generate(cfg, trend["angle"])
    write_json(run / "script.json", script)
    if not cfg.dry_run:
        state.add_topic(cfg, script["topic"], script["title"])
    log(f"titre : {script['title']}  ({script['word_count']} mots)")
    for claim in script["verification_needed"]:
        log(f"À VÉRIFIER avant publication : {claim}")
    return script


def stage_video(cfg: Settings, run: Path) -> Path:
    script = read_json(run / "script.json")
    voice = run / "voice.mp3"
    words, dur, rate = tts.synthesize(cfg, script["narration"], voice)
    write_json(run / "words.json", [w.__dict__ for w in words])
    ok = cfg.min_seconds <= dur <= cfg.max_seconds
    if not ok:
        log(f"ATTENTION : durée {dur:.1f}s hors de {cfg.min_seconds}-{cfg.max_seconds}s "
            f"(vitesse {rate:+d} %). Relancer `script` ou ajuster WORDS_PER_SECOND.")
    write_json(run / "audio.json", {"duration": round(dur, 2), "rate_pct": rate, "duration_ok": ok})
    return video.build(cfg, run, script, words, voice, dur)


def stage_publish(cfg: Settings, run: Path, upload: bool = True) -> dict:
    script = read_json(run / "script.json")
    final = run / "short.mp4"
    if not final.exists():
        raise RuntimeError("short.mp4 absent : lancer d'abord l'étape `video`.")
    busy = []
    if cfg.history_from_youtube and not cfg.dry_run and upload:
        try:
            busy = youtube.channel_context(cfg)[1]
        except Exception as e:
            log(f"créneaux YouTube indisponibles ({type(e).__name__}: {e})")
    slot_key, publish_at, local = scheduler.next_slot(cfg, busy=busy)
    body = youtube.build_body(cfg, script, publish_at)
    record = {"slot": slot_key, "publish_at_utc": publish_at,
              "publish_at_local": local.isoformat(timespec="minutes"), "body": body}
    write_json(run / "publish.json", record)
    log(f"publication prévue : {local:%A %d/%m/%Y %H:%M} ({cfg.timezone}) = {publish_at}")

    if cfg.dry_run or not upload:
        log("upload non effectué (dry-run / --no-publish) ; requête enregistrée dans publish.json")
        return record

    response = youtube.upload(cfg, final, body)
    record["video_id"] = response["id"]
    record["response_status"] = response.get("status", {})
    write_json(run / "publish.json", record)
    state.reserve_slot(cfg, slot_key, publish_at, response["id"], script["title"])
    return record


def stage_run(cfg: Settings, topic: str | None = None, publish: bool = True) -> Path:
    run = stage_trends(cfg, topic)
    stage_script(cfg, run)
    stage_video(cfg, run)
    stage_publish(cfg, run, upload=publish)
    return run
