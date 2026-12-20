# Étude des réglages : pourquoi ces valeurs ?

Exécutée sur Kaggle (GPU T4) le 20/12/2026 : 310 entraînements de sélection, 30 finaux. Code : `scripts/etude_reglages.py`. Tous les scores : `figures/etude_reglages_selection.csv`.

**Conclusion.** 28 variantes essayées. Aucune combinaison choisie honnêtement ne fait mieux que nos réglages dans l'application. **Nous les gardons.**

## 1. Méthode, fixée avant de lancer

- **Un seul changement à la fois** par rapport à la référence.
- **Choix sans voir la scène notée.** Un modèle apprend sans deux scènes A et B. Ses prédictions sur B servent à choisir les réglages pour A, et inversement (10 paires).
- **Score de choix** : AP (aire précision-rappel) « chute contre le reste ».
- **Règle** : une valeur remplace la référence seulement si elle gagne plus que le bruit entre 3 graines de la référence.
- **Score final** : réentraînement sans la scène notée, 3 graines, mêmes règles que B1 et B2.

## 2. Influence de chaque réglage

![Influence des réglages](figures/influence_reglages.png)

| Réglage | Notre valeur | Essayé | Ce que montrent les essais |
|---|---|---|---|
| Augmentation (miroir, échelle, bruit) | oui | non | **Utile** : sans elle, AP - 0,04 en moyenne, écart supérieur à 0,02 dans 3 scènes sur 5 |
| Poids des classes | racine de l'inverse | aucun, inverse | Inverse complet : AP - 0,06 en moyenne, selon la scène. Aucun : pareil |
| Modèle séquentiel | GRU | régression logistique sur les points bruts | GRU meilleur en moyenne (AP - 0,06 pour la régression), pas dans toutes les scènes |
| Choix de l'époque | meilleur F1 | meilleur AP, dernière époque | Plutôt mieux que les deux autres, selon la scène |
| Classes | 6 | 2 | 6 plutôt mieux, selon la scène |
| Époques | 40 | 80 | 80 n'apporte rien (§3) |
| Taille, couches, dropout, pas, régularisation | 128, 2, 0,3, 0,001, 0,01 | 2 ou 3 valeurs chacun | Différences de l'ordre du bruit |
| Taille des lots | 64 | 32, 128 | 32 : pareil. 128 : un peu moins bon |
| Résumé de la séquence | moyenne | max, attention | Attention : AP + 0,05 en moyenne, mieux dans 4 scènes sur 5, moins bon dans une. Max : pareil |
| Confiance des points | oui | non | Différence de l'ordre du bruit |
| Vitesse des points | oui | non | **Non confirmé** : AP + 0,03 sans elle, AUC - 0,006 |
| Architecture | GRU | LSTM, TCN, Transformer | LSTM : pareil. Transformer et TCN : AP + 0,07 à 0,08 en moyenne, mais moins bons dans au moins une scène |

Chaque variante n'a qu'une graine : un écart inférieur à 0,02 environ ne veut rien dire.

## 3. Courbes d'apprentissage : pourquoi 40 époques ?

![Courbes sur 80 époques](figures/courbes_80_epoques.png)

| Époque | Perte, entraînement | Perte, validation | F1, validation | AP, validation |
|---|---|---|---|---|
| 5 | 0,71 | **0,92** | 0,58 | 0,96 |
| 10 | 0,43 | 0,98 | 0,62 | 0,97 |
| 20 | 0,19 | 1,03 | 0,63 | 0,97 |
| 40 | 0,05 | 1,34 | 0,63 | 0,97 |
| 80 | 0,01 | 1,57 | 0,64 | 0,97 |

- **Le classement n'évolue presque plus après 10 à 20 époques.** 40 suffisent largement ; 80 ne servent à rien.
- **La perte de validation remonte vers la 10e époque : c'est du surapprentissage.** Le modèle ne se trompe pas plus souvent, mais il devient trop sûr de lui.
- Conséquence : **une P(chute) de 99 % ne veut pas dire « 99 % de chances »**. C'est un score, d'où le second regard.
- On garde les poids de la meilleure époque (médiane : 15), pas ceux de la dernière. Cela limite l'effet.

## 4. Scores finaux

| Au seuil 0,5 | Rappel, modèle seul | Vidéos touchées | Rappel, second regard | Vidéos touchées | F1 |
|---|---|---|---|---|---|
| Nos réglages (rapport) | 87,9 % | 21,0/69 | 85,0 % | 13,3/69 | 0,86 |
| Nos réglages, réentraînés ici | 90,1 % | 24,3/69 | 86,2 % | 15,0/69 | 0,86 |
| Réglages choisis par l'étude | 85,3 % | 19,0/69 | 83,3 % | 13,3/69 | 0,85 |

Réglages choisis contre nos réglages réentraînés, avec le second regard : rappel - 2,8 points [-6,2 ; + 0,3], vidéos touchées - 2,4 points [-7,2 ; + 1,9]. **Aucune différence établie.**

- **Le choix change d'une scène à l'autre** (TCN pour trois scènes, Transformer pour une, LSTM pour une). Il n'y a donc pas de « meilleur réglage » avec 5 scènes.
- Les réglages choisis classent mieux les fenêtres (AP 0,79 contre 0,70 ; AUC sur UR Fall 0,92 contre 0,88). Ce gain ne se retrouve pas dans les alertes : un bon score par fenêtre ne garantit pas une bonne alerte.
- Vérification ajoutée après coup : en changeant le seuil pour avoir environ 15 vidéos touchées avec le second regard, nos réglages gardent environ 87 % de rappel, les réglages choisis environ 84 %.
- **Contrôle utile** : notre modèle réentraîné retrouve les chiffres du rapport (85,0 et 86,2 % de rappel). Les résultats sont reproductibles.

## 5. Limites
- Une seule graine par variante en sélection : avec 28 essais, certains « gains » sont dus au hasard.
- Les réglages sont étudiés un par un : les combinaisons ne sont pas toutes explorées.
- L'AP par fenêtre n'est pas l'objectif réel (les alertes). C'est la règle fixée au départ, nous ne l'avons pas changée après coup.
- Non étudiés ici : remplissage des trous, modèle de pose.

## 6. Pourquoi des fenêtres de 3 s ?
Essayé : le même GRU réentraîné avec des fenêtres de 2 s (30 entraînements sur Kaggle : 2 durées, 5 scènes, 3 graines). Code : `scripts/duree_fenetre.py`.

**Règle fixée avant de lancer** : 2 s remplace 3 s seulement si le gain de rappel, clips courts complétés, est établi (intervalle à 95 % sans 0) et si les fausses alarmes n'augmentent pas de façon établie.

| Clips courts complétés, 118 chutes datées | 3 s | 2 s | Différence [95 %] |
|---|---|---|---|
| Rappel, modèle seul | **94,4 %** | 91,2 % | - 3,1 points [-7,6 ; + 1,1] |
| Vidéos sans chute touchées, modèle seul | 25,0/71 | 21,0/71 | - 5,6 points [-13,1 ; + 1,4] |
| Rappel, second regard | **90,4 %** | 88,1 % | - 2,3 points [-6,5 ; + 2,3] |
| Vidéos sans chute touchées, second regard | 15,0/71 | 15,0/71 | 0,0 point [-5,2 ; + 5,2] |

**Conclusion : nous gardons 3 s.** 2 s n'apporte aucun gain de rappel. Aucune différence n'est établie, ni dans un sens ni dans l'autre. L'idée de départ (une fenêtre plus courte retrouverait les chutes brèves) n'est pas confirmée : compléter les clips courts suffit.

Ces modèles sont réentraînés pour cette comparaison : leurs chiffres diffèrent un peu de ceux de l'application (90,1 % et 13,3/71). 2,5 s et 1,5 s n'ont pas été essayées.
