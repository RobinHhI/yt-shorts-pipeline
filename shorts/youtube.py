"""Upload YouTube : vidéo PRIVÉE + publishAt (publication programmée) + déclaration synthétique."""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

from .config import Settings
from .util import log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]  # readonly : historique et créneaux déjà programmés
RETRY_STATUS = {500, 502, 503, 504}


def get_service(cfg: Settings):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    from_env = bool(cfg.yt_token_json)  # mode sans disque (tâche planifiée) : jeton dans YT_TOKEN_JSON
    if from_env:
        creds = Credentials.from_authorized_user_info(json.loads(cfg.yt_token_json), SCOPES)
    elif cfg.yt_token_file.exists():
        creds = Credentials.from_authorized_user_file(str(cfg.yt_token_file), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.refresh_token:
            creds.refresh(Request())
        elif from_env:
            raise RuntimeError("YT_TOKEN_JSON sans refresh_token : refaire `python main.py auth` en local.")
        else:
            if not cfg.yt_client_secrets.exists():
                raise RuntimeError(f"Fichier OAuth introuvable : {cfg.yt_client_secrets} "
                                   "(YT_CLIENT_SECRETS_FILE, type « Application de bureau »).")
            flow = InstalledAppFlow.from_client_secrets_file(str(cfg.yt_client_secrets), SCOPES)
            creds = flow.run_local_server(port=0)
        if not from_env:
            cfg.yt_token_file.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def build_body(cfg: Settings, script: dict, publish_at: str) -> dict:
    return {
        "snippet": {
            "title": script["title"],
            "description": script["description"],
            "tags": script["tags"],
            "categoryId": cfg.yt_category_id,
            "defaultLanguage": cfg.language,
            "defaultAudioLanguage": cfg.language,
        },
        "status": {
            "privacyStatus": "private",          # obligatoire pour que publishAt soit pris en compte
            "publishAt": publish_at,             # ISO 8601, UTC
            "selfDeclaredMadeForKids": cfg.yt_made_for_kids,
            "containsSyntheticMedia": cfg.yt_contains_synthetic,
            "embeddable": True,
            "publicStatsViewable": True,
        },
    }


def upload(cfg: Settings, video: Path, body: dict) -> dict:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    yt = get_service(cfg)
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media,
                             notifySubscribers=cfg.yt_notify)
    response, retries = None, 0
    while response is None:
        try:
            status, response = req.next_chunk()
            if status:
                log(f"upload {int(status.progress() * 100)} %")
        except HttpError as e:
            if e.resp.status in RETRY_STATUS and retries < 8:
                retries += 1
                time.sleep(min(2 ** retries, 60))
            else:
                raise RuntimeError(f"Échec YouTube ({e.resp.status}) : {e.content.decode('utf-8', 'ignore')[:500]}") from e
        except (ConnectionError, TimeoutError, OSError):
            if retries >= 8:
                raise
            retries += 1
            time.sleep(min(2 ** retries, 60))

    st = response.get("status", {})
    log(f"vidéo créée : https://youtube.com/shorts/{response['id']}")
    log(f"statut : {st.get('privacyStatus')} / publishAt={st.get('publishAt')} / "
        f"synthétique={st.get('containsSyntheticMedia')}")
    if st.get("privacyStatus") != "private" or not st.get("publishAt"):
        log("ATTENTION : la vidéo ne semble pas programmée, à vérifier dans YouTube Studio.")
    return response


def channel_context(cfg: Settings, n: int = 40) -> tuple[list[str], list[datetime]]:
    """Titres des derniers uploads + dates publishAt des vidéos déjà programmées (état lu chez YouTube)."""
    yt = get_service(cfg)
    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    playlist = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="snippet,contentDetails", playlistId=playlist,
                                    maxResults=min(n, 50)).execute().get("items", [])
    titles = [i["snippet"]["title"] for i in items]
    ids = [i["contentDetails"]["videoId"] for i in items]
    times: list[datetime] = []
    if ids:
        for v in yt.videos().list(part="status", id=",".join(ids)).execute().get("items", []):
            pa = v["status"].get("publishAt")
            if pa:
                times.append(datetime.fromisoformat(pa.replace("Z", "+00:00")))
    return titles, times
