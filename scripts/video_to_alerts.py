"""Chaîne locale complète sur CPU : vidéo -> pose + suivi -> fenêtres -> modèle ONNX -> alertes, avec les temps mesurés.
Usage : python scripts/video_to_alerts.py <video> [seuil] [--save squelette.npz]"""
import sys, pathlib, numpy as np
from time import perf_counter
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from src.preprocess.pose import PoseTracker, extract_video
from src.preprocess.windows import make_windows, WIN_S
from src.model.detector import FallDetector, AlertGate, CLASSES

args = [a for a in sys.argv[1:] if not a.startswith('--')]; video = args[0]; thr = float(args[1]) if len(args) > 1 else 0.5
tr = PoseTracker(); print('modèle de pose :', tr.name)
t0 = perf_counter(); r = extract_video(video, tr); t_pose = perf_counter() - t0
if '--save' in sys.argv: np.savez_compressed(sys.argv[sys.argv.index('--save') + 1], sk=r['sk'], idx=r['idx'], fps=r['fps'], size=r['size'])
det = FallDetector(thr=thr); fps = r['fps']; lignes = []; t1 = perf_counter()
for pid, sk in r['persons'].items():                                        # une alerte par personne : le silence après alerte ne vaut que pour elle
    gate = AlertGate(thr)
    for a, X, c in make_windows(sk, fps):
        p = det.predict_proba(X)[0]; t_dispo = (a + int(round(WIN_S * fps))) / fps
        lignes.append((t_dispo, pid, p, gate.update(t_dispo, p[0])))
dt = perf_counter() - t1; n_win = len(lignes)
for t_dispo, pid, p, alerte in sorted(lignes, key=lambda x: (x[0], x[1])):
    print(f'disponible={t_dispo:6.1f}s  personne={pid:<3d} P(chute)={p[0]:.2f}  classe={CLASSES[p.argmax()]:22s}{" <-- ALERTE" if alerte else ""}')
n = len(r['sk']); print(f'\n{n} images analysées à {fps:.1f} img/s effectives | pose+suivi : {r["ms_pose"]:.0f} ms/image '
      f'(≈ {1000 / max(r["ms_pose"], 1e-9):.1f} images/s sur ce CPU) | fenêtrage + modèle + affichage : {1000 * dt / max(n_win, 1):.1f} ms/fenêtre | personnes suivies : {len(r["persons"])} | couverture de la principale : {np.isfinite(r["sk"][:, 0, 0]).mean():.0%}')
