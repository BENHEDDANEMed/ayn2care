# Audit des données avant la V2 (phase 0)

Audit du 21/12/2026, fait avant tout nouvel entraînement. Rien n'a été réentraîné ni changé dans l'application.

Commande pour refaire les chiffres, depuis `ayn2care/` :

```
python scripts/audit_v2.py pieces
```

La partie « pieces » demande les vidéos du livrable 1.

Entrées : `data/processed/` (197 squelettes, `events.csv`, `oof_seeds_nano_vit.npz`, `videos_test/`) et `data/annotations/annotations.csv`. Le test de la pose (§3, N3 et N4) ajoute l'argument `pose <vidéos>` et demande `yolo26n-pose.pt`.

## 1. Les 7 constats du plan

| # | Constat | Preuve | Verdict |
|---|---|---|---|
| 1 | Les gestes confondus ont presque toujours été absents de l'entraînement, et la pièce peut trahir la réponse | « Se pencher » n'existe que dans UR Fall (13 vidéos). « S'allonger » : 16 vidéos dans UR Fall, 3 dans Le2i. Quand UR Fall est la scène testée, « se pencher » est bien classé sur **0 %** des 94 fenêtres (3 graines) et « s'allonger » sur **0 à 1,8 %** des 164. Coffee_room_01 ne contient que des chutes (47 vidéos). Home_01 a 28 chutes et 2 autres vidéos. | **Confirmé.** Petite nuance : Home_01 n'est pas « que des chutes », mais il s'en faut de 2 vidéos. |
| 2 | Une étiquette par vidéo pour les activités | `A4b`, cellule 4 : toutes les fenêtres d'une vidéo sans chute reçoivent l'étiquette de la vidéo (`cls`). | **Confirmé** dans le code. La part de fenêtres mal étiquetées n'est pas mesurée : il faudrait des étiquettes datées. |
| 3 | On perd la personne pendant la chute | Sortie de `A4c`, 9 vidéos : personne suivie / au moins une personne détectée. n 640 : 0,48 / 0,68. m 640 : 0,73 / 0,83. x 1280, conf 0,10 : 0,78 / 0,88. n 1280 : 0,51. | **Confirmé**, chiffres identiques. |
| 4 | 3 paires de doublons | Squelettes identiques : Home_01 2 et 3, Home_01 20 et 21, Home_02 49 et 50. Aucune autre paire, même en tolérant 2 px d'écart. | **Confirmé.** Voir aussi N5. |
| 5 | Régler encore le GRU ne sert à rien | `ETUDE_REGLAGES.md` : 28 variantes, 370 entraînements. La perte de validation est au plus bas à l'époque 5 (0,92), puis remonte : 0,98 à l'époque 10, 1,34 à l'époque 40. | Repris des documents, **non recalculé** : il faudrait relancer les essais sur Kaggle. |
| 6 | Le squelette seul généralise mal (littérature) | Sources externes. | **Non vérifié ici.** |
| 7 | La vitesse de descente ne sépare pas « tomber » de « s'allonger » : AUC 0,63 [0,49 ; 0,77] | Le calcul de ce chiffre n'est pas dans le dépôt. Ma mesure (plus forte descente du bassin sur la fenêtre, en longueurs de tronc par seconde) donne **AUC 0,77 [0,55 ; 0,90]** sur 660 fenêtres, avec un tirage par vidéo. | **Conclusion confirmée, chiffre non reproduit.** La séparation reste faible et incertaine. Le chiffre cité doit indiquer le script qui le produit. |

## 2. Ce qui est sain

- **Le prétraitement de Kaggle est identique à celui de l'application.** `src/preprocess/windows.py`, rejoué sur les 197 squelettes, redonne les **2568 fenêtres** de `oof_seeds_nano_vit.npz` : mêmes vidéos, mêmes centres, et **0 étiquette différente**, en partant de `events.csv` et de `annotations.csv`.
- **La pose est reproductible.** Sur la vidéo d'origine (`video1.avi` = Coffee_room_01, vidéo 1), `PoseTracker` en local, sur processeur, redonne le squelette de Kaggle (GPU) **au pixel près** (écart médian et 95e centile : 0,0 px).
- **Ordre des points et miroir.** L'échange gauche/droite de l'augmentation (`SWAP`, A6b et A7) est correct pour les 17 points COCO.
- **Cadence.** Le fichier `.avi` lu est à 25 images/s, comme le dit le README de Le2i. Les 197 squelettes gardent une image sur 2 : cadence de 12,5 images/s pour Le2i et 15 pour UR Fall.

## 3. Ce qui nous avait échappé

| # | Constat | Preuve | Gravité | Correction |
|---|---|---|---|---|
| N1 | **Coffee_room_01 et 02 sont la même pièce, Home_01 et 02 aussi.** « Une scène laissée de côté » ne teste donc pas une pièce nouvelle dans Le2i. | Corrélation médiane des fonds de vidéo : Coffee_room_01 / 02 = **0,95** (0,94 et 0,96 à l'intérieur de chaque scène). Home_01 / 02 = **0,77** (0,77 dans Home_01). Coffee / Home = −0,05. | **Haute** | En phase 1, regrouper par pièce (Coffee, Home, UR Fall). Les AUC de 0,98 à 1,00 entre scènes de Le2i (`B4_test_inter_scenes.md`) mesurent une nouvelle vidéo dans une pièce déjà vue. Il faut le dire dans le rapport. |
| N2 | **Dans UR Fall, chutes et activités sont filmées dans des pièces différentes.** La pièce donne la réponse. | Corrélation des fonds : chutes / activités = **0,28**. Entre chutes : 0,95. Aucun groupe de fonds ne mélange les deux. | **Haute pour le regard sur l'image** (phase 4). Moyenne pour le squelette : ses coordonnées sont centrées et mises à l'échelle, mais l'angle de vue reste. | Phase 4 : contrôle « fond seul, personne masquée » obligatoire sur UR Fall. Ne pas noter un modèle d'image sur UR Fall sans ce contrôle. Phase 1 : chercher des activités filmées dans les mêmes pièces que les chutes. |
| N3 | **Une vidéo réencodée change le squelette.** | Même vidéo, même code : `.avi` d'origine = 0,0 px d'écart. MP4 du livrable 1 (H.264, crf 23) = **0,6 px** médian, 3,5 px au 95e centile, présence du bassin différente sur **7,6 %** des images. Sur 6 vidéos : bassin vu sur 93 % des images avec le MP4, contre 99 % dans les squelettes d'entraînement. | Moyenne | Pour « Chambres en direct », utiliser les squelettes `.npz`, ne pas relancer la pose sur les MP4 : c'est déjà ce que fait Zineb. Phase 3 : mesurer l'effet de la compression (crf 23, 28, 35). Une vraie caméra compresse. |
| N4 | **Réglage `conf` différent.** A4 appelait `track()` sans `conf` (Ultralytics met alors 0,1). `PoseTracker` passe `conf=0,25`. | Ultralytics 8.4, `Model.track` : `conf = 0.1 if kwargs.get("conf") is None`. Mesuré sur 6 vidéos : bassin vu sur 93,2 % des images avec 0,1 et 93,1 % avec 0,25. | Faible (aucun effet mesuré) | Aligner `PoseTracker` sur A4 (`conf=None`), pour que l'application reproduise exactement l'entraînement. Fichier de la partie A. |
| N5 | **Le choix de l'époque de A7 voit un doublon des deux côtés.** | `GroupShuffleSplit(test_size=0,15, random_state=0)` : Home_02 49 est dans l'entraînement, 50 dans la validation. | Faible | Retirer les doublons (phase 1), et choisir l'époque sur un jeu entier laissé de côté (plan, §5). |
| N6 | **Fenêtres et pas ne sont pas exactement de 3 s et 0,5 s.** | Le2i : 38 images = 3,04 s, pas de 0,48 s. UR Fall : 45 images = 3,00 s, pas de 0,533 s. | Faible : même code dans l'application | À écrire dans le contrat. À recalculer pour toute nouvelle cadence (OmniFall, GMDCSA-24). |
| N7 | **Dates des chutes d'UR Fall estimées.** | `events.csv` : 11 durées sur 22 sont de 0,27 s ou moins, et la plus courte fait 0,07 s. Les dates officielles existent (`UR_dates_officielles.md`). | Moyenne (déjà connu, `TACHES_A.md`, tâche 2) | Phase 1 : passer aux dates officielles avant le point de départ (phase 2). |
| N8 | **29 chutes sur 118 commencent avant 3 s.** Aucune fenêtre ne voit l'avant de la chute. | `events.csv`. | Moyenne (déjà dans A3) | À compter à part dans chaque résultat. Les nouvelles données doivent avoir du temps avant la chute. |

## 4. Non vérifié

- **Mêmes acteurs.** Les copies Kaggle ne donnent pas l'identité des personnes. Dans Le2i, les mêmes acteurs semblent revenir d'une scène à l'autre : c'est à confirmer à l'œil. Avec N1, c'est une raison de plus de regrouper par pièce et non par scène.
- **Étiquettes fausses.** Elles n'ont pas été relues à l'œil. Un test automatique sur la descente du bassin dans l'image n'est pas fiable : la profondeur fausse la hauteur, et certaines chutes de Coffee_room_01 ne montrent aucune descente dans l'image.
- **Constats 5 et 6.** Ils demandent des calculs sur Kaggle ou des sources externes.

## 5. Décisions à prendre avant la phase 1

**Décision du 21/12/2026, avec Zineb (PR #20) :** les quatre décisions valent **pour la V2 seulement**. Pour le rendu, on gèle le modèle actuel, `events.csv` et les squelettes : les chiffres publiés ne changent pas, et ces points sont écrits comme limites et perspectives dans le rapport.

1. **Unité du « jeu laissé de côté » :** les pièces (Coffee, Home, UR Fall), et non les 5 scènes. Cela change le protocole de la PR #18 (`--par`), qui est à Zineb.
2. **Doublons :** garder une vidéo par paire, la plus petite par numéro.
3. **UR Fall :** dates officielles, et contrôle de la pièce avant tout modèle d'image.
4. **Pose :** `conf=None` dans `PoseTracker`, et effet de la compression mesuré en phase 3.
