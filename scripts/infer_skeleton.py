"""Test d'inférence local sur un fichier de squelettes A4 (npz avec sk, fps).
Usage : python scripts/infer_skeleton.py data/processed/skeletons/<id>.npz [seuil]"""
import sys, pathlib, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from src.preprocess.windows import make_windows, WIN_S
from src.model.detector import FallDetector, AlertGate, CLASSES

z = np.load(sys.argv[1]); thr = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5; fps = float(z['fps'])
det = FallDetector(thr=thr); gate = AlertGate(thr)
for a, X, c in make_windows(z['sk'], fps):
    p = det.predict_proba(X)[0]; t = c / fps; t_dispo = (a + int(round(WIN_S * fps))) / fps     # une fenêtre n'est complète qu'à sa fin
    flag = ' <-- ALERTE' if gate.update(t_dispo, p[0]) else ''
    print(f'centre={t:6.1f}s  disponible={t_dispo:6.1f}s  P(chute)={p[0]:.2f}  classe={CLASSES[p.argmax()]:22s}{flag}')
