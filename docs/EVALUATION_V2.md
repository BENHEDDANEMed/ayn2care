# Évaluation V2 : comparer des modèles sur des jeux jamais vus

Partie B du plan V2. Rien ici ne change l'application : `evaluate.py`, `decider.py` et les chiffres publiés restent les mêmes.

## Ce que l'ancienne évaluation ne permettait pas

| Limite de `evaluate.py` | Conséquence avec de nouveaux jeux | V2 |
|---|---|---|
| Une vidéo qui n'est pas Le2i est traitée comme UR Fall, à 30 img/s | Instants faux, sans message d'erreur | Jeu et cadence obligatoires dans le fichier |
| Une seule chute gardée par vidéo | Chutes oubliées | Toutes les chutes comptent |
| Alarme « tardive » sans limite de durée | Fausses alarmes cachées dans les vidéos longues | 10 s après la chute, puis fausse |

À seuil égal, les deux évaluations donnent les mêmes résultats, vidéo par vidéo, sur nos prédictions actuelles (`tests/test_generalisation.py`).

## 1. Avant l'entraînement : contrôler le découpage

```
python scripts/verifier_donnees.py splits_v2.csv --squelettes data/processed/skeletons
```

Colonnes : `video`, `dataset`, `sujet`, `role` (`entrainement` ou `test_verrouille`), `classes` (séparées par `|`).
Le script cherche : jeu ou sujet des deux côtés, vidéos identiques, geste présent dans moins de 2 jeux, test verrouillé absent.
Il ne sait pas reconnaître une même personne dans deux jeux différents, ni une copie ré-encodée.

**Sur nos données actuelles, il trouve 5 erreurs** : 3 paires de vidéos identiques, « se pencher » dans un seul jeu, aucun test verrouillé.
« S'allonger » passe le contrôle, mais Le2i n'en a que 3 vidéos : regarder aussi les effectifs.

## 2. Après l'entraînement : comparer

```
python scripts/comparer_modeles.py REF=ref.npz NOUVEAU=v2.npz --evenements events.csv --budget 0.2 --sensibilite 0.1 0.3
```

Fichier : `P` (graines, N, 6), `y`, `group`, `dataset`, et `t` en secondes (ou `cf` et `fps`). Facultatif : `scene`, `sujet`.
`P` contient des **probabilités** (après softmax), dans l'ordre de `CLASSES`. `t` est en secondes de la vidéo d'origine.
Pour noter le modèle tel qu'il tourne, enregistrer aussi la moyenne des 3 graines comme une seule graine : `P` de forme (1, N, 6).

- **Seuil** : choisi sur les autres jeux, au meilleur rappel sous le budget de vidéos sans chute touchées. La grille va jusqu'à 0,999999.
- **Budget non tenu** : si aucun seuil ne convient, le tableau l'écrit (« Budget tenu : non ») et aucun verdict n'est donné.
- **Sensibilité** : le résultat est aussi donné à 10 % et 30 %. Le verdict se lit au budget principal, 20 %, fixé d'avance.
- **Comparaison** : mêmes vidéos, tirage au hasard par sujet (sinon par vidéo) dans chaque jeu, correction de Holm.
- **Verdict** : « adopter » seulement si un gain est établi sans perdre sur l'autre mesure. Les chutes perdues sont nommées.

## 3. Premier résultat sur nos prédictions actuelles

Seuil choisi sur les autres scènes, budget 20 %, modèle seul (sans second regard) :

| Modèle | Rappel [95 %] | Vidéos sans chute touchées [95 %] |
|---|---|---|
| GRU | 66,7 % [58,6 ; 74,5] | 27,1 % [18,1 ; 36,9] |
| Transformer | 72,9 % [65,3 ; 79,8] | 24,2 % [15,5 ; 33,3] |

- La différence n'est pas établie (rappel : +6,2 points [-0,3 ; 12,7], p = 0,062).
- **Correction** (relecture de Mohamed, PR #18) : la première version donnait 68,4 % au GRU. Pour Home_02, aucun seuil jusqu'à 0,999 ne tenait le budget (23,2 % de vidéos touchées ailleurs) et le script ne le disait pas. Avec la grille prolongée, le seuil est 0,9998 et le budget est tenu partout.

Le même calcul à trois budgets :

| Budget | GRU : rappel, vidéos touchées | Transformer : rappel, vidéos touchées | Verdict |
|---|---|---|---|
| 10 % | 13,6 %, 22,2 % | 30,5 %, 17,4 % | adopter le Transformer |
| **20 % (principal)** | 66,7 %, 27,1 % | 72,9 %, 24,2 % | gain non établi |
| 30 % | 87,0 %, 30,9 % | 85,6 %, 30,0 % | gain non établi |

- **Le verdict dépend donc du budget.** À 10 %, les deux modèles perdent plus des deux tiers des chutes : aucun n'est utilisable à ce niveau, et ce résultat ne suffit pas pour changer de modèle.
- **Une graine à la fois, ou les trois ensemble ?** Le tableau fait la moyenne des résultats de chaque graine. En moyennant d'abord les probabilités des 3 graines, à 20 %, le GRU passe à 81,4 % de rappel (27,5 % de vidéos touchées) et le Transformer à 72,0 % (24,6 %) : gain du Transformer non établi, et l'ordre s'inverse. Comparer les modèles V2 sous cette seconde forme, la plus proche du modèle livré.
- Seules 3 scènes ont des vidéos sans chute : UR Fall (38), Home_02 (23), Coffee_room_02 (8). Pour les scènes Le2i, le seuil vient donc surtout d'UR Fall.
- **Le seuil ne se transporte pas.** Réglé pour 20 % sur Le2i, il touche 49 % des vidéos sans chute d'UR Fall avec le GRU.
- Ces chiffres ne remplacent pas ceux du rapport (87,9 % à seuil 0,5) : ils répondent à une autre question, à budget imposé.

## 4. Lit ou sol : `src/decision/surface.py` (description, sans effet sur les alertes)

Entrée : squelette et surfaces, au format proposé pour `scene.json` :

```json
{"video": "...", "w": 320, "h": 240, "surfaces": [{"classe": "lit", "polygone": [[20, 120], [160, 120], [160, 170]], "score": 0.9}]}
```

Classes : `lit`, `canape`, `chaise`, `fauteuil_roulant`, `sol`. Coordonnées en pixels de l'image du squelette.
Un fauteuil ordinaire compte comme `canape` ; `fauteuil_roulant` est réservé aux fauteuils roulants.
`lire_scene(scene, size)` refuse un fichier dont `w` et `h` diffèrent de `size` dans le `.npz`. Le `fps` de `relation` est celui du squelette (12,5 ou 15).
Sortie : surface avant, surface après, trajet (par exemple `lit -> sol`) et part d'images lisibles.

- Dans l'application, les surfaces viennent des **zones dessinées par chambre** (page `Zones`, route `/v1/zones`), au même format que `scene.json`.
- Le module **décrit** et n'annule rien. La règle de décision viendra quand elle pourra être mesurée sur de vraies scènes.
- Testé seulement sur des squelettes simulés. Il manque les surfaces des 19 vidéos « s'allonger ».
- Limite principale : tout se passe dans l'image, sans profondeur.
