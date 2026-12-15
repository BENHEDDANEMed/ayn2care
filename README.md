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

## Pile technique
| Couche | Outil | Pourquoi |
|---|---|---|
| Langage | Python | Standard du deep learning et de la vision |
| Pose | YOLO-pose (Ultralytics) | 17 points par personne, léger, temps réel sur CPU |
| Suivi | ByteTrack | Garde l'identité d'un résident d'une image à l'autre |
| Vidéo | OpenCV | Lecture des vidéos et flux de caméras IP |
| Données | NumPy, Pandas | Fenêtrage des séquences, fichiers `.npz`, analyse exploratoire |
| Modèle temporel | PyTorch (Transformer, GRU, option ST-GCN) | Tester et comparer plusieurs architectures |
| Évaluation | scikit-learn | Matrice de confusion, rappel, découpage par sujet |
| Entraînement | Kaggle (GPU gratuit) | Pas de GPU local |
| Inférence | ONNX Runtime | CPU local, ≥ 15 images/s, aucune image ne quitte l'établissement |
| API | FastAPI + JWT + WebSocket | Rapide, documentée, authentifiée, alertes temps réel |
| Interface | Web (framework à choisir : Streamlit ou React) | Accessible sans installation |
| Notifications | Email / Telegram | Alerte simple avec accusé de réception |
| Déploiement | Docker | Même environnement partout |
| Collaboration | Git + GitHub | Travail à deux en parallèle |

Choix clés : squelettes plutôt que réseau vidéo 3D (léger, anonyme) ; Transformer plutôt que LSTM seul (relie l'avant, le pendant et l'après) ; ONNX en local plutôt que cloud (vie privée, Loi 09-08).
