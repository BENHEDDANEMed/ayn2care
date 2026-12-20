# B3 : erreurs du modèle actuel

Modèle GRU + vitesse, prédictions hors-pli, 3 graines, second regard compris. Scripts : `scripts/erreurs.py`, `scripts/clips_courts.py`, `scripts/statistiques.py`.

## 1. Pourquoi 17,7 chutes sur 118 sont manquées

| Cause | Chutes manquées (moyenne des 3 graines) | Que faire ? |
|---|---|---|
| Clip de moins de 3 s, aucune fenêtre | 6,0 | **Corrigé** (§2) |
| Modèle muet, bassin peu visible pendant la chute | 5,0 | Meilleur squelette ou meilleure caméra |
| Annulée par le second regard | 3,0 | Prix des fausses alarmes en moins |
| Aucune fenêtre près de la chute (pose perdue) | 2,0 | Comme ci-dessus |
| Alerte hors délai | 1,0 | - |
| Modèle muet alors que le bassin est visible | 0,7 | La seule vraie erreur du réseau |

**À retenir.** Quand la personne est bien visible, le modèle se tait très rarement. La plupart des échecs viennent de ce qu'il reçoit : clip trop court, ou corps caché.

| Groupe (hors clips courts) | Chutes | Rappel |
|---|---|---|
| Bassin visible sur au moins la moitié de la chute | 65 | 95 % |
| Bassin visible sur moins de la moitié | 47 | 82 % |

C'est un lien, pas une preuve de cause : les chutes mal vues sont aussi dans d'autres scènes, avec d'autres angles.

## 2. Clips de moins de 3 s

**Avant.** Le modèle attend 3 s. Un clip plus court ne donnait aucune fenêtre, et l'application répondait « Pas de chute. Rien à faire. » C'était le cas de 15 vidéos sur 197, dont 13 chutes.

**Maintenant.**
1. Si rien n'a pu être analysé, l'application répond « Analyse impossible. Vérifiez sur place. »
2. Un clip de 1 à 3 s est complété au début : on répète la première pose visible, comme si la personne était restée immobile avant. La fin du clip n'est pas touchée (`completer`, `src/pipeline.py`).

**Mesure.** 3 modèles réentraînés sans aucune vidéo d'UR Fall. Règle fixée avant de lancer : au moins 5 chutes sur 6 par graine, au plus une nouvelle fausse alarme.

| Clips courts | Nombre | Modèle seul | Avec le second regard |
|---|---|---|---|
| Chutes datées | 6 | 6 / 6 / 6 | **6 / 6 / 6** |
| Chutes non datées | 7 | 5 / 5 / 5 | 5 / 5 / 5 |
| Sans chute | 2 | 1 / 1 / 0 | **0 / 0 / 0** |

Contrôle : les 38 vidéos sans chute plus longues, coupées à 2,3 s puis complétées, n'alarment pas plus que les vidéos entières (7 / 7 / 5 contre 16 / 16 / 14). Compléter ne fabrique donc pas d'alarmes.

| Application (avec second regard) | Avant | Après |
|---|---|---|
| Rappel sur les 118 chutes datées | 85,0 % | **90,1 %** |
| Rappel sur les 126 chutes | 79,6 % | **88,4 %** |
| Vidéos sans chute touchées | 13,3 / 69 | 13,3 / 71 |

Calcul : (100,3 + 6) / 118 et (100,3 + 6 + 5) / 126. Pour les chutes non datées, on sait seulement que le système alerte dans le clip, pas s'il alerte au bon moment.

**Limites.** Le gain vient d'UR Fall seulement, sur 13 clips. Une caméra réelle filme en continu : ce cas concerne surtout les vidéos envoyées à la main.

## 3. Fausses alarmes

| Base | Activité | Vidéos | Modèle seul | Avec second regard |
|---|---|---|---|---|
| UR Fall | S'allonger volontairement | 16 | 10,7 | **9,3** |
| UR Fall | Se pencher, ramasser | 13 | 5,0 | 0 |
| Le2i | S'asseoir | 23 | 1,7 | 1,7 |
| UR Fall | S'asseoir | 9 | 1,0 | 1,0 |
| Le2i | S'allonger | 3 | 0,7 | 0,7 |
| Le2i | Autre | 5 | 2,0 | 0,7 |

S'allonger représente 9,3 des 13,3 vidéos touchées. Le squelette ne dit pas si la personne est sur un lit ou au sol. Piste réaliste : dessiner la zone du lit une fois par chambre.

## 4. Sur quoi le système alerte

| Raison de l'alerte | Alertes par graine | Part juste |
|---|---|---|
| Squelette perdu après une descente | 71,3 | 88 % |
| Au sol, ne se relève pas | 16,0 | 77 % |
| Ne se redresse pas, hauteur incertaine | 13,7 | 85 % |
| Au sol, immobile | 9,0 | 100 % |
| Squelette perdu pendant l'alarme | 6,3 | 68 % |

Deux alertes sur trois disent « la personne n'est plus visible », pas « elle est au sol ». L'interface l'écrit ainsi (« n'est plus visible. À vérifier »).
