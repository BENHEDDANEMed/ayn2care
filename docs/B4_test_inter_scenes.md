# B4 — Test entre scènes (et de Le2i vers UR Fall)

**Méthode.** Chaque scène est évaluée par des modèles (GRU + vitesse, 3 graines) entraînés sur les quatre autres. Seuil 0,5. Mêmes règles que B1 : rappel sur **toutes les chutes datées**. « Second regard » = règle B2 adoptée, réglages par défaut. Script : `python scripts/b4_inter_scenes.py`.

| Scène testée | Chutes | Vidéos sans chute | AUC | Rappel, modèle seul | Vidéos touchées | Rappel avec second regard | Vidéos touchées | Fausses alarmes/h (modèle → second regard) |
|---|---|---|---|---|---|---|---|---|
| Coffee_room_01 | 47 | 0 | 0,984 | 93,6 % ± 1,7 | — | 87,9 % ± 2,0 | — | 0 → 0 |
| Coffee_room_02 | 12 | 8 | 0,993 | 100 % ± 0 | 2,0 / 8 | 91,7 % ± 0 | 0,7 / 8 | 18 → 6 |
| Home_01 | 30 | 0 | 0,982 | 82,2 % ± 4,2 | — | 84,4 % ± 3,1 | — | 37 → 21 |
| Home_02 | 7 | 23 | 0,996 | 100 % ± 0 | 2,3 / 23 | 95,2 % ± 6,7 | 2,3 / 23 | 32 → 36 |
| **UR Fall (autre base)** | 22 | 38 | **0,877 ± 0,015** | 72,7 % ± 0 | **16,7 / 38** | 72,7 % ± 0 | 10,3 / 38 | 204 → 115 |
| Toutes | 118 | 69 | 0,965 ± 0,003 | 87,9 % ± 1,4 | 21,0 / 69 | 85,0 % ± 1,1 | 13,3 / 69 | 53 → 32 |

## Lecture
- **Entre scènes de Le2i**, la détection tient bien (AUC 0,98 à 1,00). La scène la plus faible est Home_01 pour le rappel (82 %).
- **De Le2i vers UR Fall**, c'est un test entre bases : le modèle n'a appris que sur Le2i. L'AUC tombe à **0,88** et environ **17 vidéos sans chute sur 38** déclenchent une alarme. La généralisation à une autre base est nettement moins bonne.
- **Le rappel de 72,7 % sur UR Fall ne vient pas du modèle :** 6 des 22 chutes datées sont des clips de moins de 3 s, sans aucune fenêtre. Les 16 autres sont détectées. Le problème d'UR Fall est celui des fausses alarmes.
- **Second regard :** il réduit les fausses alarmes surtout sur UR Fall (16,7 → 10,3 vidéos touchées), au prix de 3 points de rappel au total. Il n'aide pas sur Home_02.

## Limites
- **Peu d'exemples par scène :** 7 chutes sur Home_02 (une chute = 14 points), 12 sur Coffee_room_02.
- Coffee_room_01 et Home_01 n'ont aucune vidéo sans chute : les fausses alarmes n'y sont mesurées qu'avant la chute.
- Les scènes de Le2i partagent la même base (même caméra, mêmes conditions) : leurs scores sont optimistes.
- Un seul sens pour le test entre bases (Le2i → UR Fall). La répartition des tâches prévoyait « Le2i jamais vu » : ce sens-là (entraînement sur UR Fall seul, test sur Le2i) n'est pas fait, il demanderait un nouvel entraînement sur Kaggle avec seulement 70 vidéos. L'écart avec Le2i mélange le changement de base et des classes présentes seulement dans UR Fall (voir `RAPPORT_A_donnees.md`, section 5).
- Vidéos très courtes : les taux par heure sont fragiles, le nombre de vidéos touchées est plus fiable.
- L'architecture et la règle du second regard ont été choisies en regardant ces mêmes données.
