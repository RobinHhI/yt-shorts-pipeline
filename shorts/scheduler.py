"""Calcul du prochain créneau de publication (publishAt, ISO 8601 UTC)."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import state
from .config import Settings


def next_slot(cfg: Settings, now: datetime | None = None, busy: list[datetime] | None = None) -> tuple[str, str, datetime]:
    """Retourne (clé_de_créneau, publishAt UTC ISO 8601, heure locale).

    - créneaux locaux distincts semaine / week-end (fuseau TIMEZONE) ;
    - jamais deux vidéos sur le même créneau (registre state/schedule.json) ;
    - au moins MIN_LEAD_MINUTES dans le futur ;
    - léger décalage aléatoire stable (± SLOT_JITTER_MINUTES) pour éviter des heures trop « robotiques ».
    """
    tz = ZoneInfo(cfg.timezone)
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
    earliest = now_local + timedelta(minutes=cfg.min_lead_minutes)
    taken = state.used_slots(cfg)

    for offset in range(0, 90):
        day = now_local.date() + timedelta(days=offset)
        slots = cfg.slots_weekend if day.weekday() >= 5 else cfg.slots_weekday
        for hour, minute in slots:
            key = f"{day.isoformat()}T{hour:02d}:{minute:02d}"
            if key in taken:
                continue
            jitter = random.Random(key).randint(-cfg.slot_jitter_minutes, cfg.slot_jitter_minutes)
            local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz) + timedelta(minutes=jitter)
            if local < earliest:
                continue
            utc = local.astimezone(timezone.utc)
            if any(abs((b - utc).total_seconds()) < 40 * 60 for b in (busy or [])):
                continue  # déjà une vidéo programmée à ce moment sur la chaîne
            publish_at = utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            return key, publish_at, local
    raise RuntimeError("Aucun créneau libre dans les 90 prochains jours (vérifier PUBLISH_SLOTS_*).")
