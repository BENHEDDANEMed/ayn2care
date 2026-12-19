# Résultats de la partie B sur les données réelles

Mesurés le 19/12/2026 sur les prédictions **hors-pli** du GRU + vitesse (`oof_seeds_nano_vit.npz`, 3 graines, moyenne ± écart-type) et les 197 squelettes nano. 118 chutes datées, 69 vidéos sans chute, 0,47 h. Choix encore ouverts : rien n'est adopté.

Contrôle : les fenêtres recalculées tombent exactement aux mêmes instants que les prédictions pour 196 vidéos sur 197 (`fall_17` : 1 fenêtre recalculée, aucune prédite).

## 1. Premier regard seul (B1)
`python -m src.evaluation.evaluate data/processed/oof_seeds_nano_vit.npz data/processed/events.csv`

| Seuil | Rappel | Rappel à ± 1 s | Fausses alarmes/h | Vidéos sans chute touchées |
|---|---|---|---|---|
| 0,3 | 90,1 % ± 0,8 | 84,5 % | 56 ± 7 | 22,0/69 |
| 0,5 | 87,9 % ± 1,4 | 82,8 % | 53 ± 5 | 21,0/69 |
| 0,7 | 85,9 % ± 1,1 | 81,4 % | 45 ± 5 | 18,3/69 |
| 0,9 | 83,1 % ± 0,7 | 79,4 % | 37 ± 3 | 16,3/69 |

Le rapport A annonce environ 95 % et 65/h : il compte 110 vidéos, pas 118 chutes, et d'autres règles d'alarme. Les deux séries ne se comparent pas directement. Six chutes d'UR Fall n'ont aucune fenêtre : aucun réglage du modèle ne peut les retrouver.

## 2. Second regard actuel (B2)
`python scripts/compare_decision.py data/processed/oof_seeds_nano_vit.npz data/processed/events.csv data/processed/skeletons`

| Variante | Rappel | Fausses alarmes/h | Vidéos touchées |
|---|---|---|---|
| Premier regard seul, 0,5 | 87,9 % ± 1,4 | 53 ± 5 | 21,0/69 |
| Second regard, réglages par défaut | 76,0 % ± 0,8 | 31 ± 4 | 13,7/69 |
| Second regard, réglage imbriqué | 76,3 % ± 0,7 | 36 ± 5 | 15,7/69 |

**La version actuelle n'est pas bonne** : monter le seuil à 0,9 donne autant de fausses alarmes (37/h) et un meilleur rappel (83,1 %). Sur la moyenne des graines, elle perd 17 chutes ; 16 sont des alarmes justes **annulées à tort** :
- « sortie du champ » (5) alors que la pose est perdue pendant la chute ;
- « assise ou penchée » (5), « relevée » (3), « lit ou canapé » (3) : la descente mesurée dans l'image est trop faible.

## 3. Piste : n'annuler que si le tronc est droit
`python scripts/explorer_annulation.py`. Après 1,5 s, l'alarme est annulée seulement si la personne est visible, tronc à moins de 30° de la verticale.

| Variante | Rappel | Fausses alarmes/h | Vidéos touchées |
|---|---|---|---|
| Seuil 0,5 + tronc droit | 84,2 % ± 1,6 | 35 ± 5 | 12,3/69 |
| Seuil 0,9 + tronc droit | 81,6 % ± 1,4 | 24 ± 4 | 10,0/69 |
| Réglage imbriqué, rappel visé 85 % : seuil seul | 87,3 % ± 0,7 | 42 ± 3 | 18,3/69 |
| Réglage imbriqué, rappel visé 85 % : tronc droit | 83,6 % ± 1,6 | 33 ± 8 | 12,0/69 |

Mieux que le second regard actuel, mais ce n'est pas gratuit : environ 4 points de rappel contre un cinquième de fausses alarmes en moins. Attendre 1,5 s sans rien annuler coûte déjà environ 1 point. Délai médian : environ 1,3 s après la chute.

**Exploratoire** : règle imaginée après avoir vu ces erreurs, et 30° est la plus petite valeur essayée (30, 45, 60).

## 4. Fausses alarmes par activité
Vidéos touchées au seuil 0,5, moyenne des 3 graines ; tronc droit à 45°.

| Activité | Seuil seul | Avec « tronc droit » |
|---|---|---|
| Se pencher, UR Fall | 5,0/13 | **0/13** |
| S'allonger, UR Fall | 10,7/16 | 8,3/16 |
| S'allonger, Le2i | 0,7/3 | 0,7/3 |
| S'asseoir, UR Fall | 1,0/9 | 1,0/9 |
| S'asseoir, Le2i | 1,7/23 | 1,7/23 |
| Autre, Le2i | 2,0/5 | 0,7/5 |

S'allonger reste le problème principal : une personne allongée exprès a le tronc horizontal, comme après une chute.

## 5. Limites
- 0,47 h de vidéos très courtes : le taux par heure est fragile, le nombre de vidéos touchées est plus fiable. Un budget « par jour » ne peut pas être démontré.
- `models/budget_seuils.json` n'est pas produit : même le meilleur réglage (24/h) ferait des centaines d'alarmes par jour.
- Pas de jeu de test indépendant ; acteurs, pas de personnes âgées.
