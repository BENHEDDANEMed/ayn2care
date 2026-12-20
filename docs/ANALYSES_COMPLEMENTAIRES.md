# Analyses complémentaires

Mesurées le 20/12/2026 avec `scripts/analyses_complementaires.py`. Études d'influence sur des vidéos déjà notées : **elles ne donnent pas un score à publier et n'ont pas changé l'application.** « Établi » = intervalle à 95 % par vidéo sans zéro. Les hypothèses et les règles ont été écrites avant les calculs ; ce qui a été ajouté après est marqué (ajout).

| Analyse | Hypothèse | Règle | Résultat |
|---|---|---|---|
| **Défauts de pose** | Peu de perte jusqu'à 3 % de bruit et 30 % de points absents ; échec si hanches et jambes sont cachées | Perte établie **et** d'au moins 5 points | Confirmée (§1) |
| **Caméra** | Échelle et translation sans effet ; cadence, miroir et roulis peuvent dégrader | Tout écart établi compte | Confirmée, sauf le miroir : aucun effet établi (§2) |
| **Importance** | Bras, jambes et hanches comptent, la tête peu ; impact au milieu de la fenêtre | Baisse d'AP établie et > 0,01 | **En partie fausse** : tête importante, jambes peu, seconde moitié de la fenêtre (§3) |
| **Calibration** | P(chute) trop sûre ; la température baisse Brier et NLL | Retenue si les deux baissent de façon établie | Les deux baissent, mais non ajoutée (§4) |
| **Entraînement** | Le surapprentissage croît avec la taille ; un pas de 0,003 converge plus vite | Écart établi sur 10 paires de scènes | Vrai à la dernière époque, sans effet établi sur l'AP (§5) |
| **Puissance** | Écart minimal de 8 à 12 points ; au moins 400 chutes pour prouver 3 points | Puissance ≥ 80 % | 7 à 8 points ; 739 à 766 chutes (§6) |

## 1. Défauts de pose (118 chutes, 71 vidéos sans chute, modèles réentraînés)

| Condition | Rappel, modèle seul | Écart | Vidéos touchées, modèle seul | Écart | Rappel / touchées, second regard |
|---|---|---|---|---|---|
| Témoin | 94,4 % | - | 35,2 % | - | 90,4 / 21,1 % |
| Bruit 5 % du tronc | 93,2 % | - 1,1 [- 2,3 ; - 0,3] | 37,6 % | + 2,3 [- 0,5 ; + 5,6] | 89,3 / 23,5 % |
| 30 % de points absents | 91,5 % | - 2,8 [- 5,4 ; - 0,8] | 27,7 % | - 7,5 [- 12,2 ; - 3,3] | 89,8 / 20,2 % |
| 50 % de points absents | 85,0 % | **- 9,3 [- 14,1 ; - 5,4]** | 22,1 % | - 13,1 [- 19,2 ; - 7,5] | 84,7 / 20,2 % |
| Genoux et chevilles cachés (ajout) | 92,9 % | - 1,4 [- 5,1 ; + 2,0] | 59,6 % | **+ 24,4 [+ 15,5 ; + 33,8]** | 87,9 / 29,1 % |
| Hanches et jambes cachées | aucune fenêtre | | « analyse impossible » | | |

Limites : un seul tirage par condition ; défauts indépendants d'une image à l'autre, plus doux qu'un meuble ; la pose n'est pas rejouée.

## 2. Caméra (modèle seul, points du squelette transformés)

- **Aucun écart** : échelle × 0,5 et × 2, translation (ajout).
- **Aucun effet établi** : miroir (+ 0,6 point de rappel), cadence / 2 (- 1,4 point [- 3,4 ; + 0,6]).
- **Dégradation établie** : cadence / 3, soit 4 à 5 images/s (- 2,5 points ; + 10,3 points de vidéos touchées) ; roulis 5, 10 et 20° (- 1,3 ; - 1,7 ; - 3,5 points) ; miroir sans échanger gauche et droite (- 9,3 ; + 19,7 points).

## 3. Importance et confusion

Baisse d'AP (départ 0,70) : bras 0,32 ; tête 0,24 ; jambes 0,07 ; hanches 0,01 et confiance - 0,01 (non établies). Par tranche de 0,75 s : 0,04 ; 0,14 ; 0,32 ; 0,31. Sur Le2i seul (AP 0,94), même ordre pour les parties du corps. Dans les fenêtres « chute », la chute va de 1,58 à 2,42 s (médianes).
Limites : les groupes n'ont pas la même taille ; les hanches servent déjà d'origine ; 100 tirages pour les intervalles.

Confusion : chute reconnue à 84,2 %, exactitude à 6 classes 51,3 %, « se pencher » 0 %. Pris pour une chute : s'allonger 21,3 %, se pencher 18,8 %, au sol après chute 14,3 %.

## 4. Calibration (2 568 fenêtres, prédictions du rapport)

ECE 0,055 → 0,049 (- 0,006 [- 0,014 ; + 0,009], non établi) ; Brier 0,061 → 0,057 et NLL 0,33 → 0,24 (établis). À P ≥ 0,9 : 77 % de chutes réelles [69 ; 85] ; 202 des 256 erreurs viennent d'UR Fall, 161 d'une personne qui s'allonge (3 graines réunies).
La règle était remplie. **Nous n'ajoutons pourtant pas la température** : UR Fall reste à 0,22 d'ECE, Coffee_room_02 et Home_02 se dégradent, les alertes à 0,5 ne changent pas. L'interface affiche déjà un score sur 100, pas une probabilité.

## 5. Entraînement (340 essais, 0,40 h de GPU)

Perte de validation moins perte d'entraînement, dernière époque : 0,68 (32 unités), 1,00 (64), 1,23 (128), 1,38 (256). AP de validation : 0,963 à 0,974, aucun écart établi. Époque gardée pour la référence : 15,5 en médiane, 30 au plus. Un pas de 0,003 garde une époque plus précoce (- 5,3 [- 10,2 ; - 1,3]), sans gain d'AP.
Limites : une graine par variante ; les 10 paires partagent des scènes, donc les intervalles sont trop étroits ; AP mesurée sur les mêmes scènes que l'entraînement.

## 6. Puissance et comparaison avec la régression logistique

| Divergence entre modèles | Plus petit écart établi (8 fois sur 10) | Chances d'établir 3 points | Chutes nécessaires |
|---|---|---|---|
| 5 % | 5 points | 30 % | 434 |
| 8,5 à 8,8 % (mesurée) | 7 à 8 points | 18 à 20 % | 739 à 766 |
| 10 / 15 / 20 % | 8 / 10 / 12 points | 17 / 14 / 11 % | 870 / 1 306 / 1 742 |

Simulation : ± 1 à 2 points d'un lancement à l'autre ; nombre de chutes : formule asymptotique. Vidéos corrélées dans une scène : la puissance réelle est sans doute plus basse.

- **Par scène**, intervalle de Wilson : Home_02 100 % [65 ; 100] (7 chutes), Coffee_room_02 100 % [76 ; 100] (12), UR Fall 73 % [52 ; 87] (22). Le tirage par vidéo donne [100 ; 100] aux deux premières : ne pas le citer.
- **À 15 vidéos touchées au plus sur 69**, GRU 78,2 % contre régression 85,6 % : - 7,3 points [- 13,0 ; - 2,3]. À 20 : - 0,3 [- 4,8 ; + 4,5].
- (ajout) **Régression au seuil 0,6, sans second regard : 85,6 % et 13/69 ; application : 85,0 % et 13,3/69.** Écart - 0,6 point [- 5,6 ; + 4,2]. Seuil choisi sur les vidéos notées : à vérifier sur des vidéos nouvelles.

## Reproduire (depuis `ayn2care/`)

```
.venv\Scripts\python scripts\analyses_complementaires.py calibration confusion puissance entrainement
.venv\Scripts\python scripts\analyses_complementaires.py pose camera importance --modeles <dossier des .pt>
python scripts\analyses_complementaires.py figures --images <dossier>      # demande matplotlib
```

Entrées : `data/processed/` (squelettes, `events.csv`, `oof_seeds_nano_vit.npz`), les essais Kaggle dans `../etude_reglages/`, et 15 modèles `3.0_<scène>_g<0-2>.pt` entraînés sans la scène de leur nom. Un modèle absent est réentraîné et enregistré. Les chiffres changent alors un peu : avec un seul modèle refait sur processeur (Home_02, graine 0), le témoin garde 94,4 % de rappel mais passe de 25,0 à 23,3 vidéos touchées sur 71. Résultats : `data/processed/analyses/*.json` (non versionnés).
