#!/usr/bin/env python3
"""CLI du pipeline YouTube Shorts.

  python main.py run                 # veille -> script -> vidéo -> upload programmé
  python main.py run --dry-run       # même chose hors-ligne, sans clé ni upload (test)
  python main.py signals | ingest fichier.json   # mode sans clé LLM : Claude écrit le script
  python main.py trends|script|video|publish [--run runs/<dossier>]
  python main.py auth                # autorisation OAuth YouTube (une seule fois)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from shorts import config, pipeline
from shorts.util import log


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dry-run", action="store_true",
                        help="contenu de démo, voix factice, visuels générés, aucun upload")
    common.add_argument("--run", type=Path, help="dossier de run (défaut : le plus récent)")

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trends", parents=[common], help="veille + choix de l'angle/hook")
    t.add_argument("--topic", help="imposer un sujet au lieu de la veille")
    sub.add_parser("script", parents=[common], help="script + métadonnées")
    sub.add_parser("video", parents=[common], help="voix, visuels, sous-titres, montage")
    sub.add_parser("publish", parents=[common], help="calcule publishAt et téléverse (privé, programmé)")
    r = sub.add_parser("run", parents=[common], help="toutes les étapes")
    r.add_argument("--topic", help="imposer un sujet")
    r.add_argument("--no-publish", action="store_true", help="s'arrêter avant l'upload")
    sg = sub.add_parser("signals", parents=[common], help="tendances du jour -> fichier JSON (sans LLM)")
    sg.add_argument("--out", type=Path, default=Path("signals.json"))
    ig = sub.add_parser("ingest", parents=[common], help="importer un angle + script écrits (JSON)")
    ig.add_argument("file", type=Path)
    sub.add_parser("scenes", parents=[common], help="catalogue des scènes du style science (JSON)")
    sub.add_parser("auth", parents=[common], help="autoriser l'accès YouTube")
    args = p.parse_args()

    cfg = config.load()
    if args.dry_run:
        cfg = cfg.with_dry_run()
        log("MODE DRY-RUN : aucune clé API, aucun appel externe, aucun upload")
    cfg.runs_dir.mkdir(parents=True, exist_ok=True)
    cfg.state_dir.mkdir(parents=True, exist_ok=True)

    try:
        if args.cmd == "auth":
            from shorts import youtube
            youtube.get_service(cfg)
            log(f"autorisation OK, jeton enregistré dans {cfg.yt_token_file}")
            return 0
        if args.cmd == "scenes":
            import json
            from shorts.science import catalog
            print(json.dumps(catalog(), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "signals":
            from shorts.util import write_json
            data = pipeline.stage_signals(cfg)
            write_json(args.out, data)
            log(f"{len(data['signals'])} signaux écrits dans {args.out}")
            return 0
        if args.cmd == "ingest":
            run = pipeline.stage_ingest(cfg, args.file)
        elif args.cmd == "trends":
            run = pipeline.stage_trends(cfg, args.topic)
        elif args.cmd == "run":
            run = pipeline.stage_run(cfg, args.topic, publish=not args.no_publish)
        else:
            run = args.run or pipeline.latest_run(cfg)
            {"script": pipeline.stage_script, "video": pipeline.stage_video,
             "publish": pipeline.stage_publish}[args.cmd](cfg, run)
        log(f"terminé : {run}")
        return 0
    except RuntimeError as e:
        log(f"ERREUR : {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
