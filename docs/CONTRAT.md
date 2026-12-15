# Contrat d'interface A <-> B
- Entrée modèle : tenseur (T, 17, 3) = T images x 17 points (x, y, confiance), fenêtre 2-4 s, bassin = origine.
- Sortie : 6 probabilités : chute, au_sol_apres_chute, s_asseoir, se_pencher_ramasser, s_allonger_volontaire, autre.
- Fichier modèle : models/model.onnx (non versionné, partagé hors git).
- Données prêtes : data/processed/<dataset>/<sujet>_<clip>.npz (X, y, fps, t_debut_chute).
- Entraînement : Kaggle (GPU gratuit). Le modèle final est exporté en ONNX depuis le notebook, puis téléchargé et partagé hors git.
