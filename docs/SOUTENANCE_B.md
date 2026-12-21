# Soutenance, partie B : l'essentiel

## Le système en un schéma

```mermaid
flowchart LR
  V["Vidéo"] --> P["YOLO-pose<br/>17 points du corps"]
  P --> Q{"Assez d'images ?"}
  Q -- non --> I["Analyse impossible :<br/>vérifier sur place"]
  Q -- oui --> M["Premier regard<br/>GRU : ça ressemble à une chute ?"]
  M --> D["Second regard<br/>règles : debout après 1,5 s ?"]
  D -- "oui, visible et droite" --> N["Alerte annulée"]
  D -- "non, ou doute" --> A["Alerte au soignant"]
```

**Image à retenir.** Le premier regard est un détecteur de fumée : il sonne vite. Le second est la personne qui va voir s'il y a vraiment le feu.

## Avant / après

| Mesure | Avant | Après |
|---|---|---|
| Rappel de l'application, 118 chutes datées | 85,0 % | **90,1 %** |
| Rappel, 126 chutes | 79,6 % | **88,4 %** |
| Vidéos sans chute touchées | 13,3/69 | 13,3/71 |
| Vidéo impossible à analyser | « Pas de chute » | « Analyse impossible » |
| Incertitude | ± 1,1 (graines seulement) | Intervalle à 95 % par vidéo |
| Comparaison avec un modèle simple | Aucune | Règle et régression logistique |
| Choix des réglages | Non justifié | 28 variantes et la durée de fenêtre, 370 entraînements |

**Ce qui ne s'est pas amélioré** : les réglages (aucun gain), les fausses alarmes quand une personne s'allonge (9,3 vidéos sur 16), l'absence de test sur une base nouvelle.

## Dix questions difficiles

1. **Pourquoi un réseau de neurones ? Une règle suffirait.**
   La vitesse du bassin seule fait sonner 48 vidéos sans chute sur 69. Une régression logistique sur 55 grandeurs fait presque aussi bien que le GRU, et nous le disons. Le GRU évite de choisir ces grandeurs à la main.

2. **Votre rappel est de 85 % ou de 90 % ?**
   85,0 % avant la correction des clips courts (intervalle à 95 % : 79 à 91 %), 90,1 % après. Le gain vient de 6 chutes d'UR Fall.

3. **Pourquoi l'intervalle est-il si large ?**
   Nous avons 118 chutes. Deux fenêtres d'une même vidéo se ressemblent : c'est la vidéo qui compte, donc on tire les vidéos au hasard.

4. **Comment avez-vous choisi vos réglages ?**
   Un changement à la fois, 28 variantes, choix fait sans regarder la scène notée. Rien ne fait mieux de façon établie. L'augmentation des données est le choix le mieux justifié. Des fenêtres de 2 s au lieu de 3 s n'apportent rien non plus.

5. **Vos courbes montrent du surapprentissage.**
   Oui : la perte de validation remonte vers la 10e époque. Le classement reste stable, mais le modèle devient trop sûr de lui. On garde la meilleure époque, et on ne présente pas le score comme une probabilité.

6. **À quoi sert le second regard ?**
   Il enlève 11 points de vidéos touchées pour 2,8 points de rappel. Monter le seuil jusqu'au même niveau de fausses alarmes coûterait 14 points de rappel de plus.

7. **Avez-vous réglé votre système sur vos données de test ?**
   En partie. Chaque scène est notée par un modèle qui ne l'a pas vue. Mais Coffee_room_01 et 02 sont la même pièce, Home_01 et 02 aussi (audit de Mohamed, PR #20) : dans Le2i, la vidéo est nouvelle, pas la pièce. Seul UR Fall teste un lieu nouveau. De plus, nous avons imaginé la règle du second regard en voyant ces vidéos. Le GRU a aussi été choisi sur cette validation croisée : le score peut être un peu optimiste. Il faudrait une base nouvelle pour confirmer.

8. **Quelles chutes manquez-vous ?**
   Celles qu'on voit mal. Si le bassin est visible, le rappel est de 95 % ; sinon 82 %. Le réseau se tait sur une chute bien visible moins d'une fois sur 118.

9. **Et une personne qui s'allonge sur son lit ?**
   C'est notre principal défaut : 9,3 alarmes sur 16 vidéos. Le squelette ne montre pas le lit. Solution réaliste : dessiner la zone du lit une fois par chambre.

10. **Peut-on l'installer dans une maison de retraite ?**
    Non. Les vidéos sont jouées par des acteurs, pas par des personnes âgées, et il y aurait beaucoup trop d'alarmes par jour. C'est un prototype qui aide le soignant, pas un dispositif médical.

## Mots à savoir expliquer

| Mot | En une phrase |
|---|---|
| Rappel | Sur 100 chutes, combien sont trouvées |
| Précision | Sur 100 alertes, combien sont de vraies chutes |
| Hors-pli | Prédit par un modèle qui n'a jamais vu cette scène |
| Graine | Point de départ du hasard ; on en fait 3 pour voir si le résultat tient |
| Intervalle à 95 % | Où le vrai score se trouve probablement |
| Époque | Un passage complet sur les données d'entraînement |
