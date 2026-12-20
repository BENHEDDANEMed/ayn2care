# Travaux proposés pour la partie A

Proposition issue d'une relecture du projet (20/12/2026), à discuter dans cette PR. Rien n'a été modifié dans ton code.
Les chiffres des tâches 1 à 3 ont été recalculés deux fois sur les 197 squelettes et `events.csv`.

## À faire maintenant

### 1. Garder toutes les personnes suivies (priorité)
**Problème.** Le squelette se perd pendant la chute. Part des images où le bassin est visible, moyenne sur les 118 chutes datées :

| 2 s avant | Pendant | 2 s après |
|---|---|---|
| 93 % | 62 % | 34 % |

`extract` (`A4_extraction_squelettes`, cellule 4) et `main_person_skeleton` (`src/preprocess/pose.py`) ne gardent que l'identifiant le plus fréquent. Si ByteTrack change de numéro pendant la chute, la personne au sol est écartée. Ce n'est qu'une hypothèse : la personne peut aussi ne plus être détectée du tout.
L'essai avec la pose moyenne (`A4c_test_pose_9_videos`) donnait déjà une meilleure couverture, sans meilleure détection des chutes : faire d'abord la comparaison ci-dessous, sans relancer A4.

**À faire.**
- [ ] Retrouver `pose_test.csv` (sortie de `A4c_test_pose_9_videos`) et comparer `couv_toute_detection` à `couv_suivie`.
- [ ] Si la première est nettement plus haute, c'est le suivi : relancer A4 en enregistrant toutes les pistes, puis relier deux pistes quand la seconde commence peu après la fin de la première, et tout près.
- [ ] Si elles sont proches, c'est la détection : le dire ici avant de changer autre chose.

**Vérification.** Refaire le tableau ci-dessus. Garder les anciens squelettes pour comparer.

### 2. Dater les chutes d'UR Fall avec les étiquettes officielles
**Problème.** `ur_fall_range` (`A4b_fenetres_labels`, cellule 2) estime les dates d'après le bassin du squelette, donc d'après le signal que le modèle reçoit aussi. Une des 22 durées estimées est impossible (0,07 s) ; quatre autres (0,13 s) sont à la limite de la précision à 15 images/s.

**À faire.**
- [x] Utiliser `urfall-cam0-falls.csv`, publié avec UR Fall, au lieu de dater à l'œil (idée de Mohamed, PR #10).
- [ ] Mesurer l'erreur d'instant par rapport à l'arrivée au sol, seule date vraiment annotée.
- [ ] Décider ensemble si `events.csv` change : les chiffres B1, B2 et B4 du rapport changeraient.

**Vérification.** Donner l'écart entre les dates estimées et les dates officielles, et son effet sur l'évaluation.

### 3. Remettre les notebooks avec leurs sorties
**Problème.** Les 11 notebooks sont versionnés sans aucune sortie : personne ne peut vérifier les chiffres dans le dépôt.

**À faire.**
- [ ] Réexporter au moins `A4b_fenetres_labels`, `A6b_vitesse` et `A7_modele_final` exécutés.

## À discuter avant de commencer
Ces points sont encore en cours de vérification. Ils demandent un réentraînement : mieux vaut attendre les nouveaux squelettes de la tâche 1.

- **Découpage des plis.** Les mêmes acteurs de Le2i semblent présents à l'entraînement et au test, et Coffee_room_01/02 ou Home_01/02 sont peut-être les mêmes pièces. Le score pourrait baisser, mais il serait plus solide.
- **Choix de l'époque.** Il se fait sur le F1 des 6 classes, alors que l'application n'utilise que P(chute).
- **Étude des réglages.** Zineb a préparé un carnet Kaggle : architecture, taille, pas d'apprentissage, lots, dropout, époques, courbes d'apprentissage. Es-tu d'accord pour que Zineb le lance, ou préfères-tu le faire ?

## Ce que Zineb prend en charge
Verdict « analyse impossible » quand aucune fenêtre n'existe, clips de moins de 3 s, précision et F1 par événement, règle simple de comparaison, analyse des erreurs du modèle actuel.
