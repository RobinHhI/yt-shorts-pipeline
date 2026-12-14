# Pipeline YouTube Shorts automatisé

Veille de tendances → angle + hook → script 45-55 s + métadonnées → voix off + visuels + sous-titres dynamiques (1080x1920) → upload **privé** avec `publishAt` sur un créneau optimisé.

## Installation

```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                    # puis renseigner les clés
```

Prérequis système : **ffmpeg + ffprobe** (avec libass) dans le PATH.

## Test sans aucune clé

```bash
python main.py run --dry-run
```

Contenu de démo, voix factice (silence), visuels générés, aucun upload. Produit un vrai `short.mp4` 1080x1920 et affiche le `publishAt` calculé. Utile pour vérifier ffmpeg, la police et le rendu.

## Utilisation

| Commande | Effet |
|---|---|
| `python main.py run` | tout enchaîner : veille → script → vidéo → upload programmé |
| `python main.py run --no-publish` | s'arrêter avant l'upload (relecture humaine) |
| `python main.py run --topic "mon sujet"` | imposer un sujet au lieu de la veille |
| `python main.py trends / script / video / publish [--run runs/<dossier>]` | étapes séparées, rejouables |
| `python main.py auth` | autorisation OAuth YouTube (une seule fois) |

Chaque run écrit dans `runs/<date>_<slug>/` : `trend.json`, `script.json`, `voice.mp3`, `words.json`, `subs.ass`, `short.mp4`, `publish.json` (requête exacte envoyée à l'API).

## Configurer YouTube

1. Google Cloud Console → créer un projet → activer **YouTube Data API v3**.
2. Écran de consentement OAuth, puis identifiants → **ID client OAuth, type « Application de bureau »** → télécharger le JSON → `client_secret.json`.
3. `python main.py auth` (navigateur, connexion avec le compte de la chaîne). Pour un serveur sans navigateur, faire cette étape en local puis copier `token.json`.
4. Passer l'écran de consentement en **Production** : en mode « Test », le jeton de rafraîchissement expire au bout de 7 jours et l'automatisation s'arrête.

### Limite importante : audit du projet API

Les vidéos envoyées par `videos.insert` depuis un projet API **non audité** (créé après le 28/07/2020) sont **verrouillées en privé** par YouTube, et `publishAt` ne les publie donc pas. Pour que la programmation fonctionne réellement, le projet doit passer l'audit « YouTube API Services » (formulaire d'audit et d'extension de quota). En attendant, le pipeline fonctionne mais la mise en ligne reste manuelle dans YouTube Studio. Quota par défaut : 100 appels `videos.insert` par jour.

## Style « brainrot »

`STYLE=brainrot` dans `.env` : récit absurde à personnages originaux, 12 à 16 scènes de 2-3 s, image animée par scène (zoom punch, secousses, couleurs qui tournent, flashs), sous-titres géants de couleurs changeantes, bruitages synthétiques à chaque coupe, voix légèrement accélérée. Les images viennent de Pollinations (gratuit, sans clé, parfois des erreurs 503 : repli automatique sur un personnage dessiné localement) ; `IMAGE_PROVIDER=procedural` pour rester hors-ligne. Ne pas demander de personnages ou mèmes existants : ils appartiennent à des tiers. Si le contenu s'adresse à un public enfant, régler `YT_MADE_FOR_KIDS` selon les règles YouTube.

## Style « science » (animations maths / physique)

`STYLE=science` : vraies animations calculées par code (aucune clé, aucun réseau, rendu ~30-45 s), voix off, sous-titres mot à mot, 25-50 s. Scènes disponibles : `python main.py scenes` (double_pendulum, fourier, phyllotaxis, galton, waves, lissajous, kepler, bounce, mandelbrot, birthday, monty_hall, large_numbers, standing_waves). Chaque script JSON indique la scène, ses paramètres et des « ancres » (mots de la narration sur lesquels tombent les événements clés de l'animation). Exemples prêts à l'emploi dans `library/science/*.json` :

```
$env:STYLE="science"
python main.py ingest library/science/tournesol-angle-or.json
python main.py video
python main.py publish
```
Pour ajouter une scène : une classe dans `shorts/science/scenes.py` (méthode `render(bg, u, t)` + `anchor_u`), puis l'ajouter à `SCENES`.

## Planification (`publishAt`)

`scheduler.py` choisit le prochain créneau libre parmi `PUBLISH_SLOTS_WEEKDAY` / `PUBLISH_SLOTS_WEEKEND` (heure locale `TIMEZONE`), au moins `MIN_LEAD_MINUTES` dans le futur, avec un léger décalage aléatoire stable. Les créneaux utilisés sont mémorisés dans `state/schedule.json` : lancer `run` plusieurs fois remplit les créneaux suivants. Les créneaux par défaut (fin d'après-midi / début de soirée) sont une base raisonnable, à affiner avec YouTube Analytics (« Quand vos spectateurs sont en ligne »).

## Déclaration de contenu synthétique

`YT_CONTAINS_SYNTHETIC_MEDIA` alimente `status.containsSyntheticMedia`. YouTube demande de déclarer les contenus modifiés ou synthétiques **réalistes** (personne réelle qui dirait ou ferait ce qu'elle n'a pas fait, événements réels altérés, scènes réalistes fabriquées). Une voix de synthèse générique sur des images d'illustration n'entre en principe pas dans ce cadre, mais **à vous de trancher selon votre contenu** : passer à `true` si vous utilisez des visuels générés par IA réalistes ou une voix imitant une personne réelle. Une mention de transparence est aussi ajoutée à la description (`AI_DISCLOSURE_LINE`).

## Points de vigilance

- **Exactitude** : le LLM n'écrit que des faits issus des signaux ou solidement établis, et liste ce qui doit être vérifié (`verification_needed`, affiché dans la console et dans `script.json`). Les signaux de tendance sont surtout des titres : relire avant le créneau de publication (la vidéo reste privée jusque-là, vous pouvez la modifier ou la supprimer dans Studio).
- **Contenu répétitif** : YouTube peut démonétiser les chaînes dont le contenu est massivement produit et répétitif. Varier formats, visuels et angles, et ajouter une vraie valeur éditoriale.
- **Liens affiliés** : la description inclut une mention d'affiliation ; adapter au droit applicable.
- **edge-tts** utilise le service de synthèse vocale d'Edge de façon non officielle (pas de clé, mais sans garantie de continuité). Pour une voix « pro », ajouter un fournisseur dans `shorts/tts.py` (même interface : texte → audio + timings).
- **Pexels** : clips libres d'usage sans attribution obligatoire ; on ne peut pas les redistribuer tels quels. Sans `PEXELS_API_KEY`, des cartes animées générées localement servent de repli (pratique pour tester, moins engageant).
- **Sources de veille** : Google Trends et Google Actualités (RSS), Hacker News (API publique), Reddit (souvent bloqué sans authentification : source optionnelle, ignorée en cas d'erreur), YouTube « mostPopular » (clé `YOUTUBE_API_KEY`).

## Automatiser

```cron
# chaque jour à 9h : produit et programme 1 Short
0 9 * * *  cd /chemin/yt-shorts-pipeline && .venv/bin/python main.py run >> runs/cron.log 2>&1
```

Sous Windows : Planificateur de tâches, action `.venv\Scripts\python.exe main.py run`, dossier de démarrage = dossier du projet.

## Structure

```
main.py                 CLI
shorts/config.py        variables d'environnement
shorts/trends.py        veille + choix angle/hook
shorts/scriptgen.py     script par scènes + titre/description/tags
shorts/tts.py           voix off + timings mot à mot + ajustement de durée
shorts/visuals.py       clips Pexels ou cartes générées
shorts/subtitles.py     sous-titres ASS dynamiques + hook incrusté
shorts/video.py         montage ffmpeg 1080x1920
shorts/scheduler.py     calcul de publishAt
shorts/youtube.py       OAuth + upload reprenable
shorts/pipeline.py      orchestration des étapes
```
