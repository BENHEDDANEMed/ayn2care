# Résultats de la partie B sur les données réelles

Mesurés le 19/12/2026 sur les prédictions **hors-pli** du GRU + vitesse (`oof_seeds_nano_vit.npz`, 3 graines, moyenne ± écart-type) et les 197 squelettes nano. 118 chutes datées, 69 vidéos sans chute, 0,47 h. La règle du second regard est adoptée (§2) ; le seuil reste ouvert.

Contrôle : les fenêtres recalculées tombent exactement aux mêmes instants que les prédictions pour 196 vidéos sur 197 (`fall_17` : 1 fenêtre recalculée, aucune prédite).

## 1. Premier regard seul (B1)
`python -m src.evaluation.evaluate data/processed/oof_seeds_nano_vit.npz data/processed/events.csv`

| Seuil | Rappel | Rappel à ± 1 s | Fausses alarmes/h | Vidéos sans chute touchées |
|---|---|---|---|---|
| 0,3 | 90,1 % ± 0,8 | 84,5 % | 56 ± 7 | 22,0/69 |
| 0,5 | 87,9 % ± 1,4 | 82,8 % | 53 ± 5 | 21,0/69 |
| 0,7 | 85,9 % ± 1,1 | 81,4 % | 45 ± 5 | 18,3/69 |
| 0,9 | 83,1 % ± 0,7 | 79,4 % | 37 ± 3 | 16,3/69 |

Le rapport A annonce environ 95 % et 65/h : il compte 110 vidéos, pas 118 chutes, et d'autres règles d'alarme. Les deux séries ne se comparent pas directement. Six chutes d'UR Fall n'ont aucune fenêtre : l'application les retrouve maintenant en complétant les clips courts (`B3_erreurs.md`, §2).

**Dates de chute.** Ces chiffres utilisent les dates estimées d'UR Fall. Avec les dates officielles, à 0,5, le rappel ne change pas mais le rappel à ± 1 s passe de 82,8 % à 80,2 % ([UR_dates_officielles.md](UR_dates_officielles.md)).

## 2. Second regard (B2)
`python scripts/compare_decision.py data/processed/oof_seeds_nano_vit.npz data/processed/events.csv data/processed/skeletons`

| Variante | Rappel | Fausses alarmes/h | Vidéos touchées |
|---|---|---|---|
| Premier regard seul, 0,5 | 87,9 % ± 1,4 | 53 ± 5 | 21,0/69 |
| Version 1 (abandonnée) | 76,0 % ± 0,8 | 31 ± 4 | 13,7/69 |
| **Version 2 (adoptée), réglages par défaut** | **85,0 % ± 1,1** | **32 ± 3** | **13,3/69** |
| Version 2, réglage imbriqué, rappel visé 90 % | 85,3 % ± 0,4 | 36 ± 2 | 14,7/69 |
| Version 2, réglage imbriqué, rappel visé 85 % | 84,5 % ± 0,4 | 32 ± 5 | 13,3/69 |

**Pourquoi changer.** La version 1 annulait une alarme sur un simple doute. Sur la moyenne des graines, elle perdait 17 chutes, dont 16 alarmes justes annulées à tort : « sortie du champ » (5) alors que la pose était perdue pendant la chute, « assise ou penchée » (5), « relevée » (3), « lit ou canapé » (3). Monter simplement le seuil à 0,9 faisait mieux.

**Règle adoptée.** Après 1,5 s, l'alarme est annulée seulement si la personne est visible, tronc à moins de 30° de la verticale. Dans le doute, on alerte. Par rapport au modèle seul : environ 3 points de rappel en moins, 40 % de fausses alarmes en moins. Délai moyen : 1,4 s après la **fin** de la chute (le rapport A le mesure depuis le début : à harmoniser).

**À dire honnêtement** : la règle a été imaginée après avoir vu ces erreurs sur ces mêmes données. Le réglage imbriqué choisit les valeurs sans voir la scène évaluée, mais pas l'idée elle-même. Il faudrait des vidéos nouvelles pour confirmer. `scripts/explorer_annulation.py` garde la première exploration, sur une copie simplifiée (chiffres un peu différents).

## 3. Plusieurs personnes
L'application analyse maintenant chaque personne suivie (`person_skeletons`, PR #2), puis réunit les événements ; deux alertes à moins de 3 s n'en font qu'une. Vérifié sur des squelettes synthétiques et un clip technique (photos animées) : une personne reste debout, l'autre bascule. Avant : « pas de chute ». Maintenant : chute trouvée.

**Non mesuré sur les données réelles** : les squelettes reçus ne contiennent que la personne principale. Analyser plus de personnes peut aussi ajouter des fausses alarmes.

## 4. Fausses alarmes par activité
Vidéos touchées au seuil 0,5, moyenne des 3 graines.

| Activité | Modèle seul | Avec le second regard, version 2 |
|---|---|---|
| Se pencher, UR Fall | 5,0/13 | **0/13** |
| S'allonger, UR Fall | 10,7/16 | 9,3/16 |
| S'allonger, Le2i | 0,7/3 | 0,7/3 |
| S'asseoir, UR Fall | 1,0/9 | 1,0/9 |
| S'asseoir, Le2i | 1,7/23 | 1,7/23 |
| Autre, Le2i | 2,0/5 | 0,7/5 |

S'allonger reste le problème principal : une personne allongée exprès a le tronc horizontal, comme après une chute. La règle ne l'annule pas, et c'est assumé : rien dans le squelette ne distingue un lit du sol.

## 5. Comparaison avec des modèles simples, et vraie incertitude
`python scripts/statistiques.py`. Seuil 0,5, aucun réglage des modèles simples. Intervalles à 95 % obtenus en tirant les **vidéos** au hasard.
Le « ± » des tableaux précédents ne mesure que l'écart entre graines : **c'est l'intervalle qu'il faut citer.**

| Variante | Rappel [95 %] | Vidéos sans chute touchées [95 %] | Précision | F1 |
|---|---|---|---|---|
| Règle : vitesse du bassin | 74,6 % [66,9 ; 82,2] | 69,6 % [58,0 ; 79,7] | 60,3 % | 0,67 |
| Régression logistique | 87,3 % [81,4 ; 93,2] | 24,6 % [14,5 ; 34,8] | 83,7 % | 0,85 |
| GRU (retenu) | 87,9 % [82,2 ; 92,9] | 30,4 % [20,8 ; 40,6] | 80,6 % | 0,84 |
| Transformer | 84,2 % [78,2 ; 89,8] | 29,0 % [19,8 ; 39,1] | 78,0 % | 0,81 |
| GRU, seuil 0,99 | 70,9 % [63,3 ; 78,0] | 19,8 % [11,6 ; 28,5] | 84,5 % | 0,77 |
| Régression logistique + second regard | 82,2 % [74,6 ; 89,0] | 21,7 % [13,0 ; 31,9] | 84,3 % | 0,83 |
| **GRU + second regard (application)** | **85,0 % [78,8 ; 91,0]** | **19,3 % [11,1 ; 28,5]** | **87,0 %** | **0,86** |

Ce tableau ne contient pas la correction des clips courts. Précision = chutes détectées / (chutes détectées + fausses alarmes).

**Ce que les données établissent**
- Le second regard est utile : 11 points de vidéos touchées en moins [4 ; 19], pour 2,8 points de rappel perdus [0,3 ; 5,9].
- Monter le seuil ne le remplace pas : à fausses alarmes égales (seuil 0,99), le second regard garde 14 points de rappel de plus [9 ; 19,5].

**Ce qu'elles n'établissent pas**
- **Le GRU n'est pas meilleur qu'une régression logistique** sur 55 grandeurs simples (hauteurs, vitesses, angle du tronc) : + 0,6 point de rappel [-4,0 ; + 5,4]. Avec le second regard, l'écart est de + 2,8 points [-0,8 ; + 6,8], toujours non établi.
- GRU ou Transformer : pas de différence établie non plus.

**Comment le défendre.** Avec 197 vidéos, la difficulté n'est pas le réseau : c'est la qualité du squelette et l'ambiguïté du geste. Le GRU reste raisonnable : meilleur classement des fenêtres sur Le2i (AUC 0,989 contre 0,973), aucune grandeur à choisir à la main. Mais sur UR Fall, la régression fait mieux (0,946 contre 0,877). Nous ne prétendons pas que l'apprentissage profond était nécessaire.

## 6. Limites
- 0,47 h de vidéos très courtes : le taux par heure est fragile, le nombre de vidéos touchées est plus fiable. Un budget « par jour » ne peut pas être démontré.
- `models/budget_seuils.json` n'est pas produit : même avec le second regard (32/h), on aurait des centaines d'alarmes par jour.
- Pas de jeu de test indépendant ; acteurs, pas de personnes âgées.
