# AYN² Care : détection de chute chez les personnes âgées

EMSI · 5IASD · Sujet 16. Mohamed Benheddane (données, modèle) et Zineb Baqloul (évaluation, application).

On envoie une vidéo. L'application suit le squelette de chaque personne, cherche une chute, donne son instant et prévient le soignant, qui répond « J'y vais » puis dit si l'alerte était juste. La vidéo est effacée après l'extraction ; seul le squelette est gardé.

**Prototype universitaire, pas un dispositif médical.** Il analyse des vidéos envoyées et surveille jusqu'à 12 chambres en direct (caméras simulées par de vraies vidéos).

```text
vidéo -> squelette (YOLO-pose + ByteTrack) -> fenêtres de 3 s -> GRU (ONNX) -> second regard -> API -> interface
```

## Résultats et limites

Prédictions hors-pli, 3 graines, seuil 0,5 ; dates de chute d'UR Fall estimées.

| Système | Rappel (118 chutes datées) | Vidéos sans chute touchées |
|---|---|---|
| GRU seul | 87,9 % | 21,0 / 69 |
| GRU + second regard | 85,0 % [78,8 ; 91,0] | 13,3 / 69 |
| Avec les clips de moins de 3 s complétés | 90,1 % | 13,3 / 71 |

- **Instant** : avec les dates officielles d'UR Fall, le rappel à ± 1 s (second regard, sans les clips complétés) est de 78,8 %.
- **Autre base** : entraîné sur Le2i et testé sur UR Fall, le modèle seul touche 16,7 vidéos sans chute sur 38.
- **Point faible** : s'allonger volontairement cause 9,3 des 13,3 vidéos touchées.
- **Le GRU n'est pas établi meilleur qu'une régression logistique** (+ 0,6 point de rappel [-4,0 ; + 5,4]).
- **Vitesse** : 8 images/s sur le processeur testé (une seule vidéo), donc plus lent que la vidéo.
- Acteurs et non personnes âgées, 197 vidéos courtes, pas de jeu de test indépendant.

Sources : [RESULTATS_B](docs/RESULTATS_B.md), [B3](docs/B3_erreurs.md), [B4](docs/B4_test_inter_scenes.md), [dates officielles](docs/UR_dates_officielles.md), [choix des modèles](docs/CHOIX_MODELES.md).

## Lancer

Commandes PowerShell, depuis la racine. Copier d'abord `model.onnx` (partagé hors git) dans `models/` ; sans lui, l'API utilise un moteur de démonstration sans apprentissage et le signale.

**Tout d'un coup** (Windows) : double-clic sur `demarrer.cmd`, ou `.venv\Scripts\python demarrer.py`. Vérifie ce qui manque, lance l'API et l'interface, ouvre la page, relance l'API si elle s'arrête ou si son code change.

**Nouveau modèle** : `.venv\Scripts\python scripts\installer_modele.py <model_final.onnx> --nom="GRU V2"`. Il est essayé, puis pris en compte sans redémarrage ; `--retour` remet le précédent.

**Vidéos des chambres** : `.venv\Scripts\python scripts\preparer_chambres.py <dossier>` (vidéos de Mohamed ou du site UR Fall, jamais dans git).

**API seule** (http://localhost:8000/docs)
```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r api/requirements.txt
.venv\Scripts\python -m uvicorn api.main:app --port 8000
```

**Interface** (http://localhost:5173), dans un second terminal, avec Node 22
```powershell
.venv\Scripts\python ui/demo/scenarios.py
cd ui; npm ci; npm run dev
```

**Docker** (http://localhost:8080) : créer d'abord `.env` et les scénarios, voir [DOCKER.md](docs/DOCKER.md).
```powershell
docker compose up -d --build
```

## Tests

```powershell
Get-ChildItem tests\test_*.py -Exclude test_securite.py | ForEach-Object { .venv\Scripts\python $_.FullName }
.venv\Scripts\pip install pytest; .venv\Scripts\python -m pytest tests/test_securite.py
cd ui; npm test
```
`test_inference.py` a besoin de `models/model.onnx`.

## Structure

| Dossier | Contenu |
|---|---|
| `src/` | `preprocess` (pose, fenêtres), `model`, `decision` (second regard), `evaluation`, `pipeline.py` (chaîne complète) |
| `api/`, `ui/` | API FastAPI et SQLite ; interface React + Vite |
| `notebooks/`, `scripts/` | Entraînement sur Kaggle ; mesures et analyses locales |
| `configs/`, `tests/` | Règles d'étiquettes ; tests |
| `data/`, `models/`, `stress/` | Données et modèle, non versionnés (sauf les étiquettes manuelles) |

## Documents

- **Comprendre** : [contrat et formats](docs/CONTRAT.md), [données](docs/RAPPORT_A_donnees.md), [méthodes](docs/RAPPORT_A_methodes.md), [réglages](docs/ETUDE_REGLAGES.md), [positions basses](docs/A8_stress_substitution.md)
- **Application** : [API](docs/API.md), [interface](docs/INTERFACE.md), [sécurité et loi 09-08](docs/B8_securite.md), [Docker](docs/DOCKER.md)
- **Équipe** : [répartition](docs/REPARTITION_TACHES.md), [soutenance](docs/SOUTENANCE_B.md)

Règles : jamais de données, vidéos, modèles ni clés (`.env`) dans git ; une branche par tâche, fusion par pull request relue.
