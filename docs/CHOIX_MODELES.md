# A5 — Choix des modèles

**Entrée** : fenêtres de 3 s, 32 images, 17 points (x, y, confiance), normalisées (bassin au début de la fenêtre, longueur du tronc). Squelettes plutôt que pixels : léger, indépendant du décor, anonyme.

| Modèle | Rôle | Pourquoi |
|---|---|---|
| Transformer temporel (2 couches, d=64) | Prévu comme modèle principal, **non retenu** | Relie l'avant, le pendant et l'après de la descente sur toute la fenêtre. |
| GRU bidirectionnel (2 couches) | Prévu comme référence, **retenu** avec la vitesse des points | Modèle séquentiel classique et léger. Meilleur rappel mesuré (tableau ci-dessous). |
| ST-GCN | Non fait | Perspective : coût de mise en place élevé pour un jeu de données de cette taille. |

**Protocole** : même découpage, même augmentation (miroir gauche/droite, échelle ±10 %, bruit léger), même perte (entropie croisée pondérée par racine de l'inverse de la fréquence), 3 graines par modèle. Validation croisée « une scène laissée de côté » (5 plis : Coffee_room_01, Coffee_room_02, Home_01, Home_02, UR Fall) : chaque scène sert une fois de test ; l'époque est choisie sur 20 % des vidéos restantes. Il n'y a pas de jeu de test indépendant en plus.

**Limites à écrire dans le rapport** : 197 vidéos, fenêtres chevauchantes (83 %), UP-Fall indisponible, test entre bases dans un seul sens (Le2i → UR Fall, voir `B4_test_inter_scenes.md`), modèle entraîné avec les dates d'UR Fall estimées d'après la descente du bassin (dates officielles disponibles depuis, voir `UR_dates_officielles.md`), une étiquette par vidéo pour les activités, squelette souvent perdu pendant la chute (suivi et détection, voir `TACHES_A.md` tâche 1).

## Résultats de la validation croisée (5 scènes, 3 graines, moyenne ± écart-type)
| Variante | AUC | Rappel à 0,5 | Fausses alarmes/h à 0,5 |
|---|---|---|---|
| Transformer, nano | 0,957 ± 0,002 | 92,4 % ± 2,1 | 76 ± 4 |
| GRU, nano | 0,955 ± 0,002 | 89,4 % ± 0,9 | 61 ± 7 |
| Transformer, pose moyenne | 0,955 ± 0,005 | 90,6 % ± 2,4 | 105 ± 5 |
| Transformer + vitesse, nano | 0,971 ± 0,001 | 91,5 % ± 1,1 | 72 ± 1 |
| **GRU + vitesse, nano (retenu)** | 0,965 ± 0,003 | 95,2 % ± 2,3 | 65 ± 3 |

- **Pose plus grosse** : meilleure couverture des squelettes (0,87 contre 0,78) mais pas de gain de détection, plus de fausses alarmes : non retenue.
- **Vitesse des points** : gain net d'AUC pour les deux architectures ; le GRU gagne ≈ 6 points de rappel à fausses alarmes comparables. Retenu.
- Le choix de l'architecture a été fait sur cette même validation croisée (optimisme possible). Seules 2 graines sur 3 dépassent 95 % de rappel pour le GRU + vitesse.

**Attention au rappel :** ce tableau compte les 110 chutes qui ont au moins une fenêtre `chute`, sur 118 datées (6 clips UR Fall de moins de 3 s et 2 vidéos Le2i à pose trop faible). Chiffres à citer, sur les 118 avec les règles de `src/evaluation/evaluate.py` :

| GRU + vitesse, seuil 0,5 | Rappel sur 118 | Source |
|---|---|---|
| Modèle seul | 87,9 % | `RESULTATS_B.md` §1 |
| Application (second regard) | 85,0 % | `RESULTATS_B.md` §2 |
| Application, clips courts complétés | 90,1 % | `B3_erreurs.md` §2 |

**Ce que la suite a montré** : le GRU n'est pas prouvé meilleur qu'une régression logistique sur 55 grandeurs simples, ni que le Transformer (intervalles par vidéo, `RESULTATS_B.md` §5). L'étude des réglages (`ETUDE_REGLAGES.md`) ne trouve rien de mieux que les réglages actuels : ils sont gardés, fenêtres de 3 s comprises.

## Pose locale sur CPU : vitesse et fidélité (A4/A7)
Mesure sur une seule vidéo Le2i (`Coffee_room_01/video (1).avi`, 320×240, 25 img/s, chute des images 48 à 80), CPU 12 cœurs, modèle nano `yolo26n-pose`, ByteTrack, 15 img/s cibles (une image sur deux). Script : `scripts/bench_pose.py`. Une seule exécution : les temps varient avec la charge de la machine.

| Taille d'image | Temps par image | Images/s | Couverture (réf. Kaggle 92 %) | Écart médian aux points de Kaggle | P(chute) max |
|---|---|---|---|---|---|
| **640 (réglage d'entraînement)** | 125 ms | 8,0 | 92 % | 0,0 px | 1,00 |
| 480 | 76 ms | 13,2 | 86 % | 2,0 px | 1,00 |
| 320 | 42 ms | 23,7 | 51 % | 6,9 px | 0,87 (3 fenêtres) |

- À 640, le code local reproduit exactement le squelette de Kaggle ; le calcul prend environ 1,6 fois la durée de la vidéo.
- La cible ≥ 15 images/s n'est atteinte qu'à 320, où la couverture s'effondre : non retenu.
- Export ONNX du modèle de pose : pas de gain (135 ms à 640) et couverture dégradée à 480 (56 %) : non retenu.
- Piste : 480 est le meilleur compromis mesuré, à confirmer sur plus de vidéos (le modèle a été entraîné avec des squelettes à 640). Atteindre 15 img/s avec la fidélité de 640 demande un GPU ou un CPU plus rapide.
- Temps par fenêtre sur CPU : environ 4 ms pour le modèle de chute seul (ONNX Runtime) ; environ 14 ms dans la boucle de `video_to_alerts.py`, qui compte aussi le découpage en fenêtres et l'affichage.
