from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path
from typing import Any


def log(msg: str) -> None:
    print(f"[shorts] {msg}", flush=True)


def slugify(text: str, max_len: int = 40) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_len].strip("-") or "short"


def read_json(path: Path | str, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(path: Path | str, data: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def run(cmd: list[str], cwd: Path | str | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8"
        )
    except FileNotFoundError as e:
        raise RuntimeError(f"Commande introuvable : {cmd[0]} (installer ffmpeg et le mettre dans le PATH)") from e
    except subprocess.CalledProcessError as e:
        tail = (e.stderr or "").strip().splitlines()[-15:]
        raise RuntimeError(f"Échec de {cmd[0]} :\n" + "\n".join(tail)) from e


def ffmpeg(args: list[str], cwd: Path | str | None = None) -> None:
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], cwd=cwd)


def probe(path: Path | str) -> dict:
    out = run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)]
    ).stdout
    return json.loads(out)


def duration(path: Path | str) -> float:
    return float(probe(path)["format"]["duration"])
