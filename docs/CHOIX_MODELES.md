# A5 — Choix des modèles

**Entrée** : fenêtres de 3 s, 32 images, 17 points (x, y, confiance), normalisées (bassin au début de la fenêtre, longueur du tronc). Squelettes plutôt que pixels : léger, indépendant du décor, anonyme.

| Modèle | Rôle | Pourquoi |
|---|---|---|
| Transformer temporel (2 couches, d=64) | Modèle principal | Relie l'avant, le pendant et l'après de la descente sur toute la fenêtre. |
| GRU bidirectionnel (2 couches) | Référence | Modèle séquentiel classique et léger, pour mesurer ce que l'attention apporte. |
| ST-GCN | Non fait | Perspective : coût de mise en place élevé pour un jeu de données de cette taille. |

**Protocole** : même découpage, même augmentation (miroir gauche/droite, échelle ±10 %, bruit léger), même perte (entropie croisée pondérée par racine de l'inverse de la fréquence), 3 graines par modèle, sélection sur la validation uniquement, test une seule fois sur la scène Home_02 de Le2i.

**Limites à écrire dans le rapport** : 197 vidéos, fenêtres chevauchantes (83 %), UP-Fall indisponible, test inter-scène dans la même base (Le2i) et non inter-dataset, début/fin de chute d'UR Fall estimés d'après la descente du bassin, une étiquette par vidéo pour les activités.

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
