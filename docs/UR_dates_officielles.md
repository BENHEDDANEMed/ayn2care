# Dates officielles des chutes UR Fall

Réponse à la tâche 2 de [TACHES_A.md](TACHES_A.md). Au lieu de dater les chutes à l'œil, on utilise les étiquettes
publiées avec la base (`urfall-cam0-falls.csv`, [page d'UR Fall](https://fenix.ur.edu.pl/~mkepski/ds/uf.html)) :
une étiquette par image, -1 debout, 0 en train de tomber, 1 au sol. Script : `scripts/ur_dates_officielles.py`.

## Ce que valent ces étiquettes

- Les images correspondent aux nôtres : même nombre d'images pour les 30 chutes, l'image n du fichier est notre image n-1.
- **La phase « en train de tomber » dure toujours exactement 30 images (1 s)** avant l'arrivée au sol. C'est une
  convention des auteurs : seule l'arrivée au sol est vraiment annotée. Le début officiel n'est donc pas plus exact
  que notre estimation ; il est seulement indépendant du squelette.

## Écart avec l'estimation par le bassin (22 chutes)

- Fin de chute : 0,16 s d'écart en moyenne (0,57 s au plus). L'estimation trouvait bien l'arrivée au sol.
- Début : l'estimation est en retard de 0,50 s en moyenne. C'est ce qui donnait des chutes de 0,07 s.

## Effet sur l'évaluation (prédictions hors-pli, 3 graines, sans réentraînement)

| | Dates estimées | Dates officielles |
|---|---|---|
| Rappel, modèle seul | 87,9 % | 87,9 % |
| Rappel à ± 1 s, modèle seul | 82,8 % | 80,2 % |
| Rappel à ± 1 s, second regard | 81,4 % | 78,8 % |
| UR Fall : rappel à ± 1 s | 72,7 % | 59,1 % |
| UR Fall : erreur d'instant | 0,21 s | 0,42 s |
| Fausses alarmes par heure | 53 et 32 | inchangées |

Le rappel ne bouge pas : les chutes sont trouvées. Seule la précision de l'instant baisse sur UR Fall. Avec les
anciennes dates, l'instant était jugé par le même signal (le bassin) que celui que le modèle reçoit : c'était optimiste.
Le modèle a été entraîné avec les dates estimées ; le réentraîner avec les dates officielles reste à faire.

## Erreur par rapport à l'arrivée au sol

L'arrivée au sol (première image étiquetée 1) est la seule date vraiment annotée : **c'est la référence retenue**.
Mêmes prédictions et mêmes règles que ci-dessus. Script : `scripts/ur_erreur_sol.py`.

| UR Fall (22 chutes, 3 graines) | Début officiel (sol − 1 s) | Arrivée au sol |
|---|---|---|
| Erreur d'instant (médiane) | 0,42 s | 0,57 s |
| Rappel à ± 1 s | 59,1 % | 62,1 % (41 sur 66) |

- L'instant annoncé tombe en moyenne **0,55 s avant le sol** (médiane −0,58 s), dans 81 % des cas avant : au milieu
  de la phase de chute.
- Il est à ± 1 s du sol pour 41 des 48 chutes détectées (85 %).

## Les 8 chutes non datées

7 durent moins de 3 s, donc ne donnent aucune fenêtre seules. Depuis la PR #14, l'application complète au début les
clips de 1 à 3 s (`completer`, `src/pipeline.py`) : 5 de ces 7 chutes sont alors détectées, sur chacune des 3 graines
(modèles réentraînés sans UR Fall, [B3_erreurs.md](B3_erreurs.md) §2). Le verdict « analyse impossible » ne reste que
pour les clips de moins de 1 s ou à personne trop peu visible. Les dates officielles existent pour ces 7 chutes :
les ajouter à `events.csv` permettrait de vérifier aussi l'instant annoncé (décision commune, comme pour les 22 autres).
La huitième (fall-17, 3,2 s) n'a jamais été vue par le modèle final : elle est détectée, début
annoncé à 1,47 s pour une chute officielle de 1,93 à 2,90 s.
