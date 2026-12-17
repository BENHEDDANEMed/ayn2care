"""Vitesse et fidélité de la pose locale selon la taille d'image, sur une vidéo ayant un squelette de référence (Kaggle).
Usage : python scripts/bench_pose.py <video> <squelette_reference.npz> [tailles ...]   (ex. 640 480 320)"""
import sys, pathlib, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from src.preprocess.pose import PoseTracker, extract_video
from src.preprocess.windows import make_windows
from src.model.detector import FallDetector

opts = dict(a[2:].split('=', 1) for a in sys.argv[1:] if a.startswith('--')); pos = [a for a in sys.argv[1:] if not a.startswith('--')]      # --weights=yolo26n-pose.onnx
video, ref_path = pos[0], pos[1]; sizes = [int(a) for a in pos[2:]] or [640, 480, 320]
ref = np.load(ref_path); det = FallDetector()
def pchute(sk, fps): return [(a, det.predict_proba(X)[0, 0]) for a, X, c in make_windows(sk, fps)]
pr = pchute(ref['sk'], float(ref['fps'])); print(f'référence Kaggle : {len(ref["sk"])} images, P(chute) max {max(p for _, p in pr):.2f}')
for s in sizes:
    tr = PoseTracker(weights=opts.get('weights'), imgsz=s); extract_video(video, tr, max_frames=3)            # échauffement
    r = extract_video(video, tr); n = min(len(r['sk']), len(ref['sk']))
    both = np.isfinite(r['sk'][:n, :, 0]) & np.isfinite(ref['sk'][:n, :, 0])
    d = np.linalg.norm(r['sk'][:n, :, :2] - ref['sk'][:n, :, :2], axis=-1)[both]
    p = pchute(r['sk'], r['fps'])
    print(f'imgsz {s:4d} | {r["ms_pose"]:5.0f} ms/image ({1000 / r["ms_pose"]:5.1f} img/s) | couverture {np.isfinite(r["sk"][:, 0, 0]).mean():.0%} (réf. {np.isfinite(ref["sk"][:, 0, 0]).mean():.0%}) '
          f'| écart médian aux points de référence {np.median(d):4.1f} px | P(chute) max {max(q for _, q in p):.2f} | fenêtres {len(p)}')
