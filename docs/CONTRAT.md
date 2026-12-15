# Contrat d'interface A <-> B

Version 1.0 (proposition, à valider par Zineb et Mohamed). Ce fichier est la seule référence :
toute modification passe par une pull request relue par l'autre membre.

## 1. Chaîne complète

```text
vidéo -> squelettes bruts (clip.npz) -> fenêtres X -> model.onnx -> probabilités -> décision -> API
         |                                                                          ^
         +------------- squelettes bruts, pour juger l'issue (Q2) ------------------+
```

Le code de prétraitement est dans `src/preprocess/`. L'entraînement **et** l'application importent
ce même code : aucune copie dans un notebook ou dans l'API.

## 2. Constantes

| Nom | Valeur | Remarque |
|---|---|---|
| `FPS` | 15 | Toutes les vidéos sont rééchantillonnées d'après leurs horodatages |
| `T` | 45 images | Fenêtre de 3 s |
| `PAS` | 5 images | Une prédiction toutes les 0,33 s |
| `CONF_MIN` | 0,3 | En dessous, le point est considéré comme manquant |
| `TROU_MAX` | 7 images | Trou interpolé au maximum (environ 0,5 s) |

## 3. Classes (ordre fixe)

| Indice | Classe |
|---|---|
| 0 | `chute` |
| 1 | `au_sol_apres_chute` |
| 2 | `s_asseoir` |
| 3 | `se_pencher_ramasser` |
| 4 | `s_allonger_volontaire` |
| 5 | `autre` |

## 4. Fichier de squelettes

`data/processed/<dataset>/<sujet>_<clip>_<camera>.npz` : un fichier par personne suivie et par caméra.
N = nombre d'images du clip à 15 images/s.

| Clé | Forme, type | Contenu |
|---|---|---|
| `kp_raw` | `(N, 17, 3)` float32 | x, y en **pixels** et confiance ; ordre COCO ; y augmente vers le bas |
| `t` | `(N,)` float32 | Temps en secondes depuis le début de la vidéo |
| `y` | `(N,)` int64 | Classe de **chaque image** (indices du §3) |
| `taille_image` | `(2,)` int64 | Largeur, hauteur |
| `t_debut_chute`, `t_fin_chute` | float32 | En secondes, `NaN` s'il n'y a pas de chute |
| `dataset`, `sujet`, `clip`, `camera` | texte | Servent au découpage par sujet |

Les points manquants non interpolés valent `(0, 0, 0)`. Les fenêtres ne sont pas stockées ici :
elles sont recalculées par la fonction commune.

## 5. Entrée du modèle

`X` : `(B, 45, 17, 3)` float32, B = nombre de fenêtres.

- **Origine** : milieu des hanches (points 11 et 12) sur la **première image valide de la fenêtre**,
  puis fixe sur toute la fenêtre. Ne pas recentrer chaque image : le bassin resterait à zéro et la
  descente disparaîtrait des données.
- **Échelle** : longueur médiane du torse (milieu des épaules, points 5 et 6, au milieu des hanches)
  sur la fenêtre. La médiane limite l'effet d'un torse raccourci par la perspective.
- **Confiance** : inchangée. Un point manquant reste à `(0, 0, 0)` après normalisation.
- **Fenêtre rejetée** si aucune image ne contient à la fois les hanches et les épaules.
- Les variables physiques (vitesse du bassin, angle du tronc) se calculent à partir de `X`,
  à l'intérieur du modèle. Elles ne changent pas le format d'entrée.

**Label d'une fenêtre (entraînement)** : `chute` si la fenêtre contient au moins 8 images de chute,
ou toute la chute si elle est plus courte ; sinon la classe majoritaire. La simple majorité ne convient
pas : une chute de 1 s n'occupe qu'un tiers d'une fenêtre de 3 s.

## 6. Sortie du modèle

`models/model.onnx` (non versionné, partagé hors git avec son SHA-256).

| | Nom | Forme, type |
|---|---|---|
| Entrée | `X` | `(B, 45, 17, 3)` float32 |
| Sortie | `probas` | `(B, 6)` float32, softmax déjà appliqué, somme = 1 |

Chaque prédiction est datée au **centre** de sa fenêtre. La suite des `probas[:, 0]` forme la courbe P(chute).

## 7. Fonctions partagées

| Fonction | Entrée -> sortie | Fichier |
|---|---|---|
| `extraire_squelettes(video)` | vidéo -> liste de clips (§4, sans `y`) | `src/preprocess/` |
| `fenetrer(kp_raw, t)` | squelettes -> `X`, `t_centre` | `src/preprocess/` |
| `predire(X)` | fenêtres -> `probas` | `src/model/` |
| `decider(probas, t_centre, kp_raw, t, taille_image)` | -> liste d'événements | `src/decision/` |
| `analyser(video)` | enchaîne les quatre fonctions ; appelée par l'API | `src/pipeline.py` |

Le modèle factice respecte la signature de `predire` : B peut travailler sans attendre A.

Un événement contient `debut_s`, `fin_s`, `classe`, `confiance`, `statut` (`confirme` ou `annule`) et `raison`.

## 8. Vérifications avant livraison

- Aucun sujet présent dans deux jeux (entraînement, validation, test).
- Seuil réglé sur la validation, jamais sur le test. Le2i n'est jamais vu à l'entraînement.
- Écart maximal entre les sorties PyTorch et ONNX : 1e-4 sur un lot fixe.
- Mêmes `X` dans le notebook et dans l'application pour un même clip.

## 9. À décider ensemble

| Point | Proposition |
|---|---|
| Responsable de `src/pipeline.py` | B assemble ; A fournit `extraire_squelettes`, `fenetrer` et `predire` |
| Premier `model.onnx` | A livre tôt un GRU simple, même peu précis, pour tester l'intégration |
| `T` = 45 et `PAS` = 5 | À confirmer après l'analyse des durées de chute (A3) |
