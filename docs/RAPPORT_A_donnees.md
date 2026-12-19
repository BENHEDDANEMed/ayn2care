# Partie A — Données et analyse exploratoire (A3)

Source des chiffres : notebook `A3_analyse_exploratoire` (sortie `eda_summary.json`, figures `eda.zip`), calculé sur les 2568 fenêtres issues de la pose nano.

## 1. Données utilisées
UP-Fall, prévue comme base d'entraînement principale, n'est pas disponible. L'entraînement et la validation reposent sur deux bases, soit **197 vidéos** :

| Base | Vidéos | Résolution / cadence | Remarque |
|---|---|---|---|
| Le2i (4 scènes annotées) | 127, dont 96 avec chute et 31 sans | 320×240, 25 img/s | début et fin de chute annotés |
| UR Fall (caméra 0, RGB) | 70 (30 chutes, 40 activités), dont 22 chutes datées | 30 img/s | 8 chutes écartées faute de datation fiable |

Les squelettes sont extraits à 12,5 img/s (Le2i) et 15 img/s (UR Fall). Durée totale analysée : **0,55 h (33 min)**, avec une durée médiane de 9,6 s (Le2i) et 5,1 s (UR Fall).

## 2. Qualité de la pose
Couverture du squelette (part des images où la personne est détectée) : médiane **0,80**. **15 vidéos** sont sous 50 %. Les chutes les plus difficiles sont celles où le corps devient horizontal ou caché : la pose se perd pendant la chute (voir l'analyse d'erreurs, A6c).

## 3. Les chutes
118 chutes datées (96 Le2i + 22 UR Fall). Durée médiane **0,74 s** (très inférieure à la fenêtre de 3 s), début médian à **5,2 s** dans la vidéo : il y a en général du contexte avant la chute. Une chute produit une médiane de **3 fenêtres** `chute`, mais **8 chutes n'en produisent aucune** (6 clips UR Fall de moins de 3 s, 2 vidéos Le2i à pose trop faible) : elles sortent du calcul du rappel. Conséquence : un vote ou un lissage sur plusieurs fenêtres consécutives n'apporte rien (confirmé en A6).

## 4. Déséquilibre des classes

| Classe | Fenêtres | Vidéos distinctes |
|---|---|---|
| autre | 1193 | 94 |
| s_asseoir | 521 | 32 |
| chute | 400 | 110 |
| s_allonger_volontaire | 290 | 19 |
| se_pencher_ramasser | 94 | 13 |
| au_sol_apres_chute | 70 | 22 |

Le rapport entre la plus grande et la plus petite classe est de **17**. Le nombre de **vidéos** par classe est plus parlant que celui des fenêtres, car des fenêtres d'une même vidéo se chevauchent (83 %) : les classes rares ne reposent que sur 13 à 22 vidéos. D'où l'entropie croisée pondérée par la racine de l'inverse de la fréquence et le découpage toujours par vidéo.

## 5. Les classes dépendent de la scène

| Scène | Vidéos (avec chute) | chute | après-chute | assis | pencher | allongé | autre |
|---|---|---|---|---|---|---|---|
| Coffee_room_01 | 47 (47) | 179 | 36 | 0 | 0 | 0 | 550 |
| Coffee_room_02 | 20 (12) | 54 | 9 | 160 | 0 | 104 | 404 |
| Home_01 | 30 (30) | 109 | 23 | 0 | 0 | 0 | 186 |
| Home_02 | 30 (7) | 24 | 2 | 309 | 0 | 22 | 41 |
| UR Fall | 70 (22) | 34 | 0 | 52 | 94 | 164 | 12 |

- `se_pencher_ramasser` n'existe **que dans UR Fall**. Quand cette scène est laissée de côté en validation, la classe n'a aucun exemple d'entraînement ; elle n'est évaluable que dans ce seul pli.
- `au_sol_apres_chute` est absente d'UR Fall et très rare dans Home_02 (2 fenêtres).
- Coffee_room_01 et Home_01 ne contiennent que des chutes et leurs alentours (classe `autre`) : aucune activité de repos ou de position basse.

**Risque :** le modèle peut apprendre à reconnaître la scène ou la base plutôt que l'action. Cela n'est pas démontré ici, mais cohérent avec nos résultats : F1 macro modeste en validation par scène, et fausses alarmes en bonne partie sur des vidéos où la personne s'allonge ou s'assoit vite (11 des 24 fausses alarmes de l'analyse A6c viennent de vidéos UR Fall où la personne s'allonge).

## 6. Étiquettes : doublons et bruit
- **3 paires de vidéos identiques** dans Le2i (Home_01 vidéos 20/21 et 2/3, Home_02 vidéos 49/50). Elles restent dans le même pli grâce au découpage par vidéo, mais comptent deux fois dans les effectifs.
- **80 % des fenêtres `autre`** proviennent de vidéos qui contiennent une chute (le temps avant et après la chute) : cette classe mélange donc des moments calmes de scènes de chute et, dans UR Fall et Coffee_room_02, de vraies activités.
- Les activités sont étiquetées **par vidéo**, pas par instant : une vidéo « s'asseoir » contient aussi des moments sans assise.

## 7. Limites à reporter dans la conclusion
1. UP-Fall absente : un seul test entre bases, dans un sens (entraînement sur Le2i, test sur UR Fall), avec des résultats nettement moins bons (voir `B4_test_inter_scenes.md`).
2. Données peu nombreuses (33 min, 197 vidéos), classes rares sur 13 à 22 vidéos.
3. Classes liées à la scène (section 5), donc généralisation hors de ces scènes non démontrée.
4. Personnes jouant les chutes, pas de personnes âgées, résolution faible (320×240).
5. Pose perdue pendant certaines chutes : 2 chutes irrécupérables (Home_01 vidéo 5, UR fall 19).
6. Doublons Le2i, étiquettes d'activité au niveau de la vidéo, débuts et fins de chute d'UR Fall estimés d'après la descente du bassin.
