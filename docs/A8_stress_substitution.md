# A8 — Test de substitution : positions basses sans chute

**Pourquoi.** Les clips de stress-test (prière, assise basse) n'ont pas été filmés. À la place, on mesure les fausses alarmes sur les vidéos **sans chute** déjà disponibles où la personne s'allonge, s'assoit ou se penche. Le cas de la **prière n'est pas testé** : c'est une limite du projet.

**Méthode.** Prédictions hors-pli du modèle retenu (GRU + vitesse, nano, 3 graines) : chaque vidéo est prédite par un modèle qui n'a pas vu sa scène. Seuil 0,5, une alarme = début d'une série de fenêtres au-dessus du seuil. 69 vidéos sans chute (les vidéos de `events.csv` et les 8 chutes d'UR Fall non datées sont exclues). Script : `python scripts/stress_substitution.py` (lit `data/processed/events.csv`, non versionné). Étiquettes d'activité au niveau de la vidéo (une vidéo « allongé » peut contenir des moments sans position basse).

| Groupe | Vidéos | Vidéos avec au moins une alarme (moyenne sur 3 graines) | Alarmes |
|---|---|---|---|
| Calme, Le2i (référence) | 5 | 2,0 / 5 | 2,0 |
| Assis, Le2i | 23 | 1,7 / 23 | 1,7 |
| Allongé, Le2i | 3 | 0,7 / 3 | 0,7 |
| Assis, UR Fall | 9 | 1,0 / 9 | 1,0 |
| Se pencher, UR Fall | 13 | 5,0 / 13 | 5,3 |
| **Allongé, UR Fall** | 16 | **10,7 / 16** | 12,0 |

**Lecture.**
- S'asseoir dans Le2i déclenche rarement une alarme (environ 7 % des vidéos). S'allonger et se pencher dans UR Fall en déclenchent beaucoup : **environ 2 vidéos sur 3** pour « allongé » et **2 sur 5** pour « se pencher ».
- Ce sont les classes les plus liées à la scène (voir `RAPPORT_A_donnees.md`, section 5) : quand UR Fall est laissée de côté, `se_pencher_ramasser` n'a aucun exemple d'entraînement et `s_allonger_volontaire` en a peu. Le résultat mêle donc un défaut de généralisation et la rareté de ces classes ; on ne peut pas les séparer ici.
- Les taux « par heure » (164 fausses alarmes/h au total sur les positions basses, contre 65/h sur l'ensemble de la validation) sont à prendre avec prudence : ces vidéos totalisent **environ 0,1 h** (clips d'UR Fall de quelques secondes), donc quelques alarmes suffisent à faire varier le taux. Le nombre de vidéos avec alarme est plus fiable.
- Le groupe « calme » ne compte que 5 vidéos : trop petit pour servir de référence solide.

**Ce que cela implique.** Le seuil 0,5 peut déclencher des alarmes quand une personne s'allonge volontairement ou se penche vers le sol. La parade prévue est la confirmation « au sol et immobile » côté application (tâches B2/B3), à évaluer sur ces mêmes vidéos.
