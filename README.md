# AYN²Care : détection de chute chez les personnes âgées (Sujet 16)
EMSI · 5IASD. Voir `docs/REPARTITION_TACHES.md` et `docs/CONTRAT.md`.

## Structure
- `data/` données (non versionnées) · `stress/` clips de stress-test (non versionnés)
- `notebooks/` exploration · `src/preprocess|model|decision|evaluation` code ML
- `api/` FastAPI · `ui/` interface web · `models/` ONNX (non versionné) · `tests/`

## Règles
- Ne jamais commiter de données, de vidéos, de modèles ni de clés (`.env`).
- Une branche par membre (`feat/a-...`, `feat/b-...`), fusion par pull request.

## Entraînement
- Entraînement et prétraitement lourd : notebooks **Kaggle** (GPU gratuit).
- Inférence ONNX, API, interface, évaluation : en local sur CPU.
- Récupérer `model.onnx` depuis la sortie du notebook Kaggle, le partager par Drive (hors git).
- Notebooks exportés dans `notebooks/` et commités.
