# AYN²Care (Sujet 16) — Répartition des tâches

> Plan de départ. Écarts avec ce qui est livré :
> - **Données** : UP-Fall indisponible ; Le2i sert à l'entraînement, le test entre bases va de Le2i vers UR Fall ([B4](B4_test_inter_scenes.md)).
> - **Modèle** : GRU + vitesse retenu, ST-GCN non fait ([CHOIX_MODELES](CHOIX_MODELES.md)).
> - **B2** : code dans `src/decision/decider.py` ; le fichier budget -> seuil n'est pas produit.
> - **B8** : une clé partagée, sans JWT ni rôles ; aucun clip gardé ([B8](B8_securite.md)).
> - **B9** : fait par Mohamed ([DOCKER](DOCKER.md)).

Basée sur les 12 étapes du cahier des charges et les 2 volets du sujet 16
(V1 = pipeline de détection justifié ; V2 = analyse des faux positifs / faux négatifs).

**Membre A — Données & Modèle** (étapes 3-6) · **Membre B — Évaluation & Application** (étapes 7-12)
**Attribution : Membre A = Mohamed Benheddane · Membre B = Zineb Baqloul.**

## Contrat d'interface (à figer en premier, 1 h ensemble)
- Formats, constantes et fonctions partagées : voir [CONTRAT.md](CONTRAT.md), seule référence.
- B travaille sur un modèle factice (sortie aléatoire) tant que A n'a pas livré `model.onnx`.

## Tâches communes
| # | Tâche | Étape |
|---|-------|-------|
| C1 | Analyse des besoins A-H (déjà rédigée, relecture) | 1-2 |
| C2 | Structure du projet (dépôt, dossiers, README), nom : AYN²Care | — |
| C3 | Rapport final + démo + présentation | tout |

## Membre A — Données & Modèle (V1)
| # | Tâche | Livrable | Étape |
|---|-------|----------|-------|
| A1 | Télécharger et décrire UP-Fall, UR Fall, Le2i (taille, labels, limites) | Fiche base de données | 3 |
| A2 | Correspondance des labels vers les 6 classes + découpage par sujet (pas aléatoire) | `labels_map.yaml`, splits | 3-4 |
| A3 | Analyse exploratoire des données (déséquilibre, durées, fps) | Notebook EDA | 3 |
| A4 | Pipeline de prétraitement : YOLO-pose + ByteTrack, nettoyage, normalisation, fenêtrage, augmentation (train seul) | `preprocess.py` + `.npz` | 4 |
| A5 | Justifier les méthodes : Transformer temporel vs GRU (option ST-GCN) | Tableau de choix | 5 |
| A6 | Entraînement (Kaggle, GPU gratuit), suivi des courbes | Notebooks + logs | 6 |
| A7 | Sauvegarde du prétraitement + export ONNX, test de parité | `model.onnx`, `preprocess.py` | 8 |
| A8 | Stress-test : 20-30 clips (prière, assise basse) à filmer/annoter | Dossier `stress/` | 3 |

## Membre B — Évaluation & Application (V2)
| # | Tâche | Livrable | Étape |
|---|-------|----------|-------|
| B1 | Métriques : matrice 6 classes, rappel à ± 1 s, erreur d'instant, fausses alarmes/h, images/s CPU | `evaluate.py` | 7 |
| B2 | Machine à états (issue Q2) + seuil par budget de fausses alarmes | `decision.py` | 7-8 |
| B3 | Analyse des erreurs FP/FN (V2) : quelles séquences sont confondues et pourquoi | Notebook + section rapport | 7 |
| B4 | Test inter-dataset (Le2i jamais vu) et stress-test | Tableau d'écarts | 7 |
| B5 | API FastAPI : `/v1/analyses`, `timeline`, `events`, `ack`, `settings`, `ws/alerts`, `/health` | `api/` | 10 |
| B6 | Interface web : import vidéo, chronologie, alerte, qualification, budget | `ui/` | 9 |
| B7 | Interprétation pour l'utilisateur (courbe P(chute), instant, verdict, confiance) | Écrans + texte | 9 |
| B8 | Sécurité : JWT, rôles, chiffrement des clips, Loi 09-08/CNDP, aucune image hors événement | Section + code | 11 |
| B9 | Docker + déploiement local ONNX, gestion des pannes | `docker-compose.yml` | 12 |

## Ordre de travail
1. **Jour 1** : contrat d'interface + C2 (ensemble).
2. **En parallèle** : A1→A7 ; B1, B2, B5, B6 sur modèle factice.
3. **Intégration** : A livre `model.onnx` → B branche, puis B3/B4.
4. **Fin** : A8 + B9 + C3.

Point de contrôle à chaque jalon : A et B s'échangent leurs livrables et vérifient qu'ils respectent le contrat.

## Dépendances entre tâches
- **Indépendantes dès le jour 1** (après le contrat) : A1, A5, A8, B1, B2, B5, B6 (B1, B2, B5, B6 sur modèle factice).
- **Au sein de A** : A2, A3 attendent A1 ; A4 attend A1 et A2 ; A6 attend A4 et A5 ; A7 attend A6.
- **Au sein de B** : B6 attend B5 (ou une API simulée) ; B7 attend B6 ; B8 attend B5.
- **Entre A et B** (seul vrai blocage) : B3, B4 et B9 (version finale) attendent A7. B1 se revérifie sur les vraies données dès A4.
- **Chemin critique** : A1 → A2 → A4 → A6 → A7 → B3/B4 → rapport. B peut aider A sur A3 ou A8 pendant l'entraînement.

## Méthode de travail
1. Contrat d'interface d'abord (format d'entrée/sortie du modèle).
2. Deux pistes en parallèle : A (données, modèle), B (évaluation, application sur modèle factice).
3. Itérations courtes : version simple de bout en bout, puis amélioration (Transformer seulement si la base marche).
4. Évaluation honnête : découpage par sujet, test sur Le2i jamais vu, seuil fixé par le budget de fausses alarmes.
5. Intégration régulière : revue croisée des livrables ; le vrai `model.onnx` remplace le modèle factice dès qu'il existe.
6. Du notebook au script : exploration en notebooks, puis code validé dans des scripts réutilisables par l'application.

## Répartition par module

### Vision par ordinateur (sujet 16 : détecteur de chute + analyse des erreurs)
| Tâches | Contenu |
|--------|---------|
| A1-A3 | Bases UP-Fall, UR Fall, Le2i, correspondance des labels, analyse exploratoire |
| A4 | Squelettes (YOLO-pose + ByteTrack), nettoyage, normalisation, fenêtrage, augmentation |
| A5-A6 | Choix et entraînement Transformer temporel, GRU, option ST-GCN |
| A8 | Clips du stress-test (prière, assise basse) |
| B1 | Matrice 6 classes, rappel à ± 1 s, fausses alarmes par heure |
| B2 | Machine à états (issue de la chute), seuil par budget de fausses alarmes |
| B3-B4 | Analyse des FP/FN, test inter-dataset |

### Développement d'applications intelligentes (cahier des charges, 12 étapes)
| Tâches | Contenu | Étape |
|--------|---------|-------|
| C1 | Analyse des besoins A-H | 1-2 |
| C2 | Structure du projet, nom de l'application | — |
| A7 | Sauvegarde du prétraitement, export ONNX, intégration du modèle | 8 |
| B5 | API FastAPI (REST + WebSocket), rôle et types d'API | 10 |
| B6-B7 | Interface web, interprétation des résultats pour l'utilisateur | 9 |
| B8 | Sécurité : JWT, chiffrement, Loi 09-08 | 11 |
| B9 | Docker, déploiement local | 12 |

Tâches qui servent les deux modules : A1 (description de la base) et A4 (pipeline de prétraitement), demandées par le sujet 16 et par le cahier des charges.
