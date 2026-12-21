# Contrat d'interface A <-> B

Version 3, alignée sur le code de `main` (modèle A7 : GRU + vitesse, 3 graines). Seule référence :
toute modification passe par une pull request relue par l'autre membre.

## 1. Chaîne complète

```text
vidéo -> extract_video -> squelette brut -> make_windows -> X -> FallDetector -> probas -> decider -> API
                               |                                                             ^
                               +---------- squelette brut, pour juger l'issue (Q2) ----------+
```

L'application importe `src/preprocess/` et `src/model/` sans recopier leur code.

## 2. Constantes (définies dans `src/preprocess/windows.py`)

| Nom | Valeur | Remarque |
|---|---|---|
| `WIN_S` | 3 s | Durée d'une fenêtre ; une vidéo plus courte n'en produit aucune ; l'application la complète au début à partir de 1 s (`completer`, `src/pipeline.py`) |
| `T_OUT` | 32 images | Chaque fenêtre est rééchantillonnée à 32 images |
| `STRIDE_S` | 0,5 s | Une prédiction toutes les 0,5 s environ |
| `MIN_CONF` | 0,3 | En dessous, le point est considéré comme manquant |
| `MAX_GAP_S` | 1 s | Trou interpolé au maximum |
| `MIN_PRESENT` | 0,5 | Part minimale d'images avec au moins 8 points valides |

Cadence visée : 15 images/s. On garde une image sur `round(fps / 15)`, donc la cadence effective est
12,5 pour Le2i (25 images/s) et 15 pour UR Fall. **Toujours utiliser le `fps` renvoyé, jamais 15 en dur.**

## 3. Classes (ordre fixe)

0 `chute` · 1 `au_sol_apres_chute` · 2 `s_asseoir` · 3 `se_pencher_ramasser` · 4 `s_allonger_volontaire` · 5 `autre`

## 4. Squelette brut

Sortie de `extract_video` et contenu des fichiers `<id>.npz`.

| Clé | Forme | Contenu |
|---|---|---|
| `sk` | `(N, 17, 3)` | x, y en **pixels** et confiance, ordre COCO, y vers le bas ; `NaN` si la personne est absente |
| `idx` | `(N,)` | Indice de chaque image dans la vidéo d'origine |
| `fps` | nombre | Cadence effective du squelette |
| `size` | `(largeur, hauteur)` | Taille de l'image |

Temps en secondes de l'image i : `i / fps`.

## 5. Entrée du modèle

`X` : `(B, 32, 17, 3)` float32, produit uniquement par `make_windows(sk, fps)`, qui renvoie `(debut, X, centre)`.

- Origine : milieu des hanches sur la première image valide de la fenêtre, fixe sur toute la fenêtre.
- Échelle : longueur médiane du tronc sur la fenêtre.
- Point absent : x = y = 0 et confiance 0.
- La vitesse des points est calculée à l'intérieur du modèle.

Label d'entraînement : `chute` si la fenêtre contient au moins la moitié de la chute ; sinon
`au_sol_apres_chute` si la chute est finie, sinon `autre`. Vidéos sans chute : une étiquette par vidéo.

## 6. Sortie du modèle

`models/model.onnx`, non versionné, partagé hors git avec son SHA-256.
Entrée `skeleton`, sortie `logits` `(B, 6)`. `FallDetector.predict_proba(X)` applique déjà le softmax.

Deux instants à ne pas confondre :

- `t_centre = centre / fps` : sert à dater la chute ;
- `t_dispo = debut / fps + 3 s` : moment où la prédiction existe vraiment, sert à mesurer le délai d'alerte.

## 7. Fonctions partagées

| Fonction | Responsable | Fichier | État |
|---|---|---|---|
| `PoseTracker`, `extract_video(path, tracker)` | A | `src/preprocess/pose.py` | fait |
| `make_windows(sk, fps)` | A | `src/preprocess/windows.py` | fait |
| `FallDetector.predict_proba(X)` | A | `src/model/detector.py` | fait |
| `decider(probas, t_centre, t_dispo, sk, fps, size)` -> événements | B | `src/decision/decider.py` | fait, réglages à ajuster sur les données réelles |
| `analyser(video)` -> événements et courbe P(chute) | B | `src/pipeline.py` | fait (moteur de démonstration tant que `model.onnx` manque) |

Un événement contient `debut_s`, `fin_s`, `t_alerte_s`, `confiance`, `statut` (`confirme` ou `annule`) et `raison`.
`AlertGate` reste le filtre minimal de référence, à comparer avec `decider`.

## 8. Règles de mesure

- Scores pris sur les prédictions hors-pli, jamais sur le modèle final : il a vu toutes les vidéos.
- Rappel calculé sur **toutes les chutes datées (118)**. Une chute sans fenêtre `chute` compte comme ratée.
  Les notebooks de A (A6b, A7) comptent seulement les 110 chutes qui ont une fenêtre `chute` : ne pas citer leurs 95 %.
  Chiffres à citer : `RESULTATS_B.md` et `B3_erreurs.md` (application : 90,1 % sur 118, clips courts complétés).
  Les 8 chutes d'UR Fall non datées sont signalées à part ; leurs dates officielles existent (`UR_dates_officielles.md`).
- Instant d'une chute d'UR Fall : jugé par rapport à l'arrivée au sol, seule date vraiment annotée (`scripts/ur_erreur_sol.py`).
- Seuil et règles de `decider` choisis sur les autres scènes que celle évaluée.
- Intervalles à 95 % : tirer les **vidéos** au hasard (`intervalle`, `src/evaluation/evaluate.py`), pas les fenêtres ; le « ± » entre graines ne suffit pas.
- Fausses alarmes : donner le taux par heure **et** le nombre de vidéos touchées (environ 0,5 h de vidéo au total : le taux par heure est fragile).

## 9. Livré par A à B

Tout est livré. Fichiers lourds hors git, partagés à part.

| Fichier | Sert à | État |
|---|---|---|
| `models/model.onnx` et son SHA-256 | Chaîne complète, API | livré |
| `data/processed/skeletons/*.npz` | B2, B3 | livré |
| `events.csv` et `windows.npz` | B1 | livré |
| `oof_seeds_nano_vit.npz` | B1, B2, B3 | livré |
| `requirements.txt`, notebooks avec leurs sorties | Reproductibilité | livré (A3, A4b, A4c, A6b, A6c, A7 avec sorties ; A6c sans ses figures, il analyse l'ancien Transformer) |
