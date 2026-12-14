"""État persistant : sujets déjà traités et créneaux de publication déjà pris."""
from __future__ import annotations

from datetime import datetime, timezone

from .config import Settings
from .util import read_json, write_json


def _hist_path(cfg: Settings):
    return cfg.state_dir / "history.json"


def _sched_path(cfg: Settings):
    return cfg.state_dir / "schedule.json"


def recent_topics(cfg: Settings, n: int = 30) -> list[str]:
    data = read_json(_hist_path(cfg), {"topics": []})
    return [t["topic"] for t in data["topics"][-n:]]


def add_topic(cfg: Settings, topic: str, title: str, video_id: str | None = None) -> None:
    data = read_json(_hist_path(cfg), {"topics": []})
    data["topics"].append({
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "topic": topic, "title": title, "video_id": video_id,
    })
    write_json(_hist_path(cfg), data)


def used_slots(cfg: Settings) -> set[str]:
    return set(read_json(_sched_path(cfg), {"slots": {}})["slots"].keys())


def reserve_slot(cfg: Settings, slot_key: str, publish_at: str, video_id: str, title: str) -> None:
    data = read_json(_sched_path(cfg), {"slots": {}})
    data["slots"][slot_key] = {"publishAt": publish_at, "video_id": video_id, "title": title}
    write_json(_sched_path(cfg), data)
