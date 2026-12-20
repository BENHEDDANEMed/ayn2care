# A1 — Fiche des bases de données (brouillon)

Statut : informations issues de recherches web. Les points marqués **[à vérifier]** doivent être confirmés sur la page du dataset au moment du téléchargement.

## Vue d'ensemble
| Base | Contenu | Caméras / modalités | Rôle dans le projet |
|---|---|---|---|
| UP-Fall | 17 sujets, 11 activités (5 chutes + 6 activités quotidiennes), 3 répétitions chacune | 2 caméras synchronisées 640×480 à 18 fps, plus capteurs portés, ambiants et EEG | Prévu pour l'entraînement, non utilisé (indisponible) |
| UR Fall (URFD) | 70 séquences : 30 chutes, 40 activités quotidiennes | 2 Kinect (chutes), 1 Kinect (activités), accéléromètres ; RGB, profondeur, squelettes | Activités « s'allonger », « se pencher » |
| Le2i | ≈ 191 vidéos, 4 scènes (maison, café, bureau, salle de cours) | RGB, 320×240 | Entraînement et test entre scènes |

## UP-Fall
- **Sujets :** 17 adultes sains, 18-24 ans ; 5 scénarios de chute (avant sur les mains, avant sur les genoux, arrière, côté, dans une chaise vide) et 6 activités (marche, debout, ramasser un objet, assis, saut, allongé).
- **Limites :** sujets jeunes et sains (pas de personnes âgées), chutes jouées sur matelas, décor de laboratoire. Des sources divergent sur le détail des modalités.
- **Kaggle :** aucune copie trouvée pour l'instant. Source officielle à chercher (page des auteurs, Universidad Panamericana) **[à faire]**.

## UR Fall
- **Format :** profondeur en PNG 16 bits (à remettre à l'échelle) ; les deux caméras ne sont pas strictement synchronisées. Cadence des vidéos : 30 fps selon une source secondaire **[à vérifier]**.
- **Kaggle (vérifié le 15/12/2026) :** [shahliza27/ur-fall-detection-dataset](https://www.kaggle.com/datasets/shahliza27/ur-fall-detection-dataset), version 1, 4,49 Go, environ 11,9 k fichiers, licence « Unknown », sans description. Un seul dossier : `UR_fall_detection_dataset_cam0_rgb`, donc **caméra 0, RGB uniquement** (ni profondeur, ni accéléromètre, ni caméra 1). Suffisant pour extraire des squelettes.
- **Attention :** copie non officielle, licence inconnue. La source officielle reste Rzeszów (CC BY-NC-SA 4.0) : la citer.
- **Licence :** CC BY-NC-SA 4.0, usage académique non commercial. Citer Kwolek & Kepski, *Computer Methods and Programs in Biomedicine*, 2014.
- **Limites :** petite taille (70 séquences), scènes peu variées, quelques images vides ou personnes qui marchent vers la caméra.

## Le2i
- **Annotations :** pour chaque vidéo, image de début et de fin de chute ; les deux valent 0 s'il n'y a pas de chute. Utile pour mesurer l'erreur de datation (objectif ≤ 1 s).
- **Nombre de vidéos (mesuré sur la copie Kaggle) :** 190 `.avi`, 127 annotations lisibles. Annotations absentes pour `Lecture_room` (27 vidéos), `Office` (33) et 3 vidéos de `Coffee_room` : ces 63 vidéos sont écartées du test (début/fin de chute inconnus). Reste 127 vidéos annotées dans `Coffee_room_01/02` et `Home_01/02`, dont 31 sans chute.
- **Limites :** basse résolution (320×240) ; certaines copies ont perdu des fichiers d'annotation.
- **Kaggle (vérifié le 15/12/2026) :** [tuyenldvn/falldataset-imvia](https://www.kaggle.com/datasets/tuyenldvn/falldataset-imvia), version 2, 17,44 Go, 321 fichiers, licence « Unknown ». Dossiers : `Coffee_room_01`, `Coffee_room_02`, `Home_01`, `Home_02`, `Lecture_room`, `Office`, plus `README.txt`.
- **Format (README du dataset) :** 320×240 à 25 fps. Un fichier `Annotation_files/video (i).txt` par vidéo : image de début de chute, image de fin, puis hauteur, largeur et centre de la boîte pour chaque image.
- **Citation exigée :** Charfi, Mitéran, Dubois, Atri, Tourki, *Journal of Electronic Imaging*, 22(4), 2013.
- **Alternative :** OmniFall (Hugging Face) fournit des labels unifiés pour Le2i et d'autres bases.

## À faire ensuite (A2), liste du 15/12/2026

Suite donnée : UP-Fall n'a pas été utilisé, les étiquettes sont dans `configs/labels_map.yaml` (voir [RAPPORT_A_donnees.md](RAPPORT_A_donnees.md)).

1. Télécharger chaque base (UP-Fall d'abord à localiser) et compter réellement les vidéos et annotations.
2. Remplir la table de correspondance vers les six classes (`labels_map.yaml`).
3. Les deux copies Kaggle ont une licence « Unknown » : les utiliser comme entrée de notebook, sans les republier.

## Sources
- [UP-Fall Detection Dataset: A Multimodal Approach (PMC)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6539235/)
- [UR Fall Detection Dataset (Université de Rzeszów)](https://fenix.ur.edu.pl/~mkepski/ds/uf.html)
- [Falls Prediction Based on Body Keypoints and Seq2Seq Architecture (arXiv 1908.00275)](https://arxiv.org/pdf/1908.00275)
- [OmniFall (Hugging Face)](https://huggingface.co/datasets/simplexsigil2/omnifall/blob/main/README.md)
- [Vision-based Human Fall Detection Systems using Deep Learning: A Review](https://arxiv.org/pdf/2207.10952)
