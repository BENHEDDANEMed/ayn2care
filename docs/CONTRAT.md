# Contrat d'interface A <-> B
- Entrée modèle : tenseur (T, 17, 3) = T images x 17 points (x, y, confiance), fenêtre 2-4 s, bassin = origine.
- Sortie : 6 probabilités : chute, au_sol_apres_chute, s_asseoir, se_pencher_ramasser, s_allonger_volontaire, autre.
- Fichier modèle : models/model.onnx (non versionné, partagé hors git).
- Données prêtes : data/processed/<dataset>/<sujet>_<clip>.npz (X, y, fps, t_debut_chute).
- Entraînement : Kaggle (GPU gratuit). Le modèle final est exporté en ONNX depuis le notebook, puis téléchargé et partagé hors git.
- Mise à jour A4b : fenêtres de 3 s rééchantillonnées à T = 32 images. X = (32, 17, 3) avec (x, y) = position moins le bassin au début de la fenêtre, divisée par la longueur du tronc ; 3e canal = confiance. Points absents : 0 avec confiance 0. Fichiers : `windows.npz` (X, y, group, cf, source), `events.csv`.
- Mise à jour A7 (modèle final) : entrée ONNX `skeleton` (B, 32, 17, 3) ; sortie `logits` (B, 6) = log des probabilités moyennes de 3 modèles, donc **appliquer softmax** pour obtenir les 6 probabilités (ordre : chute, au_sol_apres_chute, s_asseoir, se_pencher_ramasser, s_allonger_volontaire, autre). La vitesse des points (différence entre images) est calculée À L'INTÉRIEUR du modèle : le côté B n'envoie que les fenêtres normalisées de A4b. Seuil sur P(chute) : à fixer en B2 (0,5 ≈ 95 % ± 2 de rappel sur 110 chutes, ≈ 89 % sur les 118 datées, pour ≈ 65 fausses alarmes/h en validation croisée). Une vidéo de moins de 3 s ne produit aucune fenêtre.
