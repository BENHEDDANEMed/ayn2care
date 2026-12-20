# Partie A — Méthodes, validation croisée et résultats

Complète `RAPPORT_A_donnees.md` (données) et `CHOIX_MODELES.md` (comparaisons). Les chiffres viennent des notebooks A6b et A6b-vitesse, du script `compare_seeds.py` et de l'analyse visuelle A6c.

## 1. Chaîne de traitement
Vidéo → **YOLO-pose** (17 points COCO, famille nano) + **ByteTrack** → squelette `(T, 17, 3)` d'une personne → nettoyage → fenêtres de 3 s → modèle → 6 probabilités (`chute`, `au_sol_apres_chute`, `s_asseoir`, `se_pencher_ramasser`, `s_allonger_volontaire`, `autre`).

Choix des squelettes plutôt que des pixels : modèle léger, indépendant du décor et des visages (anonymat), mais dépendant de la qualité de la pose.

## 2. Prétraitement et étiquettes
- **Personne principale :** la piste ByteTrack présente le plus souvent dans la vidéo ; les images où elle est absente restent vides. C'est la règle d'entraînement et d'évaluation ; en inférence locale, `video_to_alerts.py` évalue désormais chaque personne suivie (effet sur les fausses alarmes non mesuré).
- **Nettoyage :** points de confiance < 0,3 écartés ; trous ≤ 1 s interpolés.
- **Fenêtres :** 3 s rééchantillonnées à 32 images, pas de 0,5 s ; fenêtre gardée si la personne est présente dans au moins 50 % des images. Les fenêtres se chevauchent donc à 83 %.
- **Normalisation :** (x, y) = position moins le bassin au début de la fenêtre, divisée par la longueur du tronc ; 3e canal = confiance (0 pour un point absent).
- **Étiquettes de chute :** `chute` si la fenêtre recouvre au moins 50 % de l'intervalle de chute annoté, `au_sol_apres_chute` si le centre de la fenêtre est après la fin de la chute, sinon `autre`. Les autres classes viennent de l'étiquette d'activité de la vidéo.

## 3. Modèles
Entrée : fenêtre `(32, 17, 3)`. Le modèle calcule lui-même les **vitesses** des points (différence entre images, ignorée si un des deux points manque), ce qui donne 85 valeurs par image (17 points × x, y, confiance, vx, vy).

| Modèle | Détail |
|---|---|
| GRU bidirectionnel (retenu) | 2 couches, 128 unités, dropout 0,2, moyenne sur le temps, dropout 0,3 puis couche linéaire |
| Transformer temporel | projection à 64 dimensions, encodage de position appris, 2 couches, 4 têtes |

**Entraînement :** AdamW (pas 1e-3, régularisation 1e-2), décroissance en cosinus, 40 époques, lots de 64. Perte : entropie croisée pondérée par la racine de l'inverse de la fréquence des classes. Augmentation (entraînement seulement) : miroir gauche/droite, échelle ±10 %, bruit léger sur les points présents. L'époque retenue est celle qui maximise le F1 macro sur la validation.

## 4. Protocole de validation croisée
- **Une scène laissée de côté à la fois** (5 plis : Coffee_room_01, Coffee_room_02, Home_01, Home_02, UR Fall). Chaque fenêtre est prédite par un modèle qui n'a jamais vu sa scène.
- Dans chaque pli, 20 % des vidéos restantes servent de validation (choix de l'époque), avec au moins 5 fenêtres `chute` de chaque côté.
- **Découpage toujours par vidéo**, jamais par fenêtre (fenêtres chevauchantes). Les doublons de Le2i restent dans la même scène, donc dans le même pli.
- **3 graines** par modèle ; on rapporte la moyenne ± l'écart-type entre graines.
- UP-Fall étant indisponible, le seul test entre bases est le pli UR Fall (entraînement sur Le2i, test sur UR Fall) : voir `B4_test_inter_scenes.md`.

**Métriques.**
- AUC « chute contre le reste », sur les fenêtres.
- **Rappel par vidéo :** une chute est détectée si, dans sa vidéo, au moins une alarme tombe sur une fenêtre `chute` ou `au_sol_apres_chute`, ou jusqu'à 1 s avant. **Il est calculé sur les 110 chutes qui ont au moins une fenêtre `chute`, sur 118 datées** (voir section 7).
- **Fausses alarmes par heure :** une alarme est le début d'une série de fenêtres au-dessus du seuil ; elle est comptée juste si elle tombe sur une fenêtre `chute` ou `au_sol_apres_chute`, ou jusqu'à 1 s avant. L'heure est le temps de vidéo couvert (nombre de fenêtres × 0,5 s).

## 5. Résultats (nano, 3 graines, moyenne ± écart-type)

| Variante | AUC | Rappel à 0,5 | Fausses alarmes/h à 0,5 |
|---|---|---|---|
| Transformer | 0,957 ± 0,002 | 92,4 % ± 2,1 | 76 ± 4 |
| GRU | 0,955 ± 0,002 | 89,4 % ± 0,9 | 61 ± 7 |
| Transformer + vitesse | 0,971 ± 0,001 | 91,5 % ± 1,1 | 72 ± 1 |
| **GRU + vitesse (retenu)** | 0,965 ± 0,003 | 95,2 % ± 2,3 | 65 ± 3 |
| Transformer, pose moyenne | 0,955 ± 0,005 | 90,6 % ± 2,4 | 105 ± 5 |

- **Vitesse des points :** gain net d'AUC pour les deux architectures. Pour le GRU, le rappel passe d'environ 89 % à environ 95 % à fausses alarmes comparables : c'est la raison du choix.
- **Pose moyenne :** meilleure couverture des squelettes (0,87 contre 0,78) mais pas de gain de détection et plus de fausses alarmes : non retenue.
- **Lissage sur k fenêtres et confirmation par la classe prédite** (P(`au_sol_apres_chute`)) : aucun gain (une chute ne couvre que 3 fenêtres en médiane). Ce résultat ne concerne que ce test : une confirmation à partir de la position réelle du squelette (tâche B2) n'est pas encore évaluée.
- **Modèle final :** GRU + vitesse entraîné sur toutes les scènes (15 % des vidéos en validation), moyenne des probabilités de 3 graines, exporté en ONNX et vérifié contre PyTorch (écart < 0,001). Taille 5,5 Mo, environ 4 ms par fenêtre sur CPU (modèle seul).
- Seuil de travail provisoire : 0,5 (environ 95 % ± 2 de rappel sur 110 chutes, environ 89 % sur les 118 chutes datées, pour environ 65 fausses alarmes/h). Le seuil définitif est fixé côté application (tâche B2).

## 6. Analyse des erreurs (A6c)
Analyse visuelle de 33 erreurs à un seuil de 0,7, sur les prédictions de la première validation croisée (avant l'ajout des vitesses, donc antérieure au modèle final).
- **24 fausses alarmes :** 21 vraies erreurs du modèle sur des étiquettes correctes (s'asseoir vite, s'allonger sur un canapé ou au sol, se pencher ; 11 viennent de vidéos UR Fall où la personne s'allonge), 3 artefacts de début de vidéo ou de pose partielle, 0 étiquette fausse.
- **9 chutes manquées :** 8 où la pose est perdue pendant la chute (corps horizontal ou masqué), 1 ambiguë. Deux chutes (Home_01 vidéo 5, UR Fall 19) sont irrécupérables avec ce détecteur de pose.
- **Test sur les 9 chutes manquées (A4c) :** un modèle de pose plus grand ou une image plus grande améliorent peu la couverture (0,48 en nano contre 0,73 en moyen, 0,81 au mieux).
- **Positions basses sans chute (A8) :** voir `A8_stress_substitution.md` : environ 2 vidéos sur 3 où la personne s'allonge dans UR Fall déclenchent une alarme à 0,5.

## 7. Limites de la méthode
0. **Chutes hors du calcul du rappel :** 8 des 118 chutes datées n'ont aucune fenêtre `chute` (6 clips UR Fall de moins de 3 s, donc sans aucune fenêtre ; 2 vidéos Le2i, Home_01 10 et 18, à la pose trop faible). Comptées comme manquées, le rappel passe d'environ 95 % à **environ 89 %** (≈ 104 sur 118). S'y ajoutent les 8 chutes d'UR Fall non datées, jamais évaluées.
1. **Optimisme possible :** l'architecture et les entrées (vitesse) ont été choisies sur la même validation croisée que celle qui sert à rapporter les résultats. Il n'y a pas de jeu de test indépendant. Seules 2 graines sur 3 dépassent 95 % de rappel pour le GRU + vitesse : le chiffre à citer est « environ 95 % ± 2 sur 110 chutes (environ 89 % sur 118) », pas 95 % seul.
2. **Un seul test entre bases, dans un sens** (Le2i → UR Fall, UP-Fall absente) et classes liées à la scène (voir le rapport sur les données).
3. **Deux définitions des fausses alarmes ont circulé** (règle stricte, puis règle tolérante qui accepte l'après-chute et 1 s avant). Seuls les chiffres de la règle tolérante apparaissent dans les tableaux ci-dessus ; les anciens chiffres ne sont pas comparables.
4. **Délai d'alerte :** une fenêtre n'est complète qu'à sa fin. L'alerte arrive environ 1,5 s après le centre de la fenêtre ; sur la vidéo Le2i testée, la première alerte tombe environ 1 s après le début de la chute (une seule vidéo, présente dans les données d'entraînement : ce n'est pas une mesure de performance).
5. **Vitesse de la pose en local :** environ 8 images/s à la taille d'origine sur CPU (voir `CHOIX_MODELES.md`), sous la cible de 15.
