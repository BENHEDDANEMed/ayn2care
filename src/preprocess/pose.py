"""Pose + suivi (YOLO-pose + ByteTrack) en local, mêmes réglages qu'en A4 (Kaggle). Un squelette par personne suivie (`person_skeletons`).
Sortie : squelette (T, 17, 3) = x, y, confiance en pixels (NaN si personne absente) -> à passer à src.preprocess.windows.make_windows."""
import numpy as np
from collections import Counter, deque
from time import perf_counter

WEIGHTS = 'yolo26n-pose.pt'      # le modèle qui reproduit les squelettes d'entraînement ; pas de repli silencieux sur un autre (voir docs/CHOIX_MODELES.md)

class PoseTracker:
    def __init__(self, weights=None, device='cpu', imgsz=640, conf=0.25):
        from ultralytics import YOLO
        self.name = weights or WEIGHTS; self.model = YOLO(self.name)        # échec de chargement = erreur (Internet nécessaire au premier lancement)
        self.device, self.imgsz, self.conf, self.first = device, imgsz, conf, True
    def reset(self): self.first = True                                    # nouvelle vidéo : suivi vierge
    def step(self, frame_bgr):
        """Une image BGR -> {identifiant de suivi: points (17, 3)}."""
        r = self.model.track(np.ascontiguousarray(frame_bgr), persist=not self.first, tracker='bytetrack.yaml', verbose=False,
                             device=self.device, imgsz=self.imgsz, conf=self.conf)[0]
        self.first = False; d = {}
        if r.boxes is not None and r.boxes.id is not None and r.keypoints is not None:
            kp = r.keypoints.data.cpu().numpy()
            for i, t in enumerate(r.boxes.id.int().cpu().tolist()): d[t] = kp[i]
        return d

def main_person_skeleton(per_frame):
    """Liste de {id: (17,3)} -> (T,17,3) de la personne présente le plus souvent (règle de A4)."""
    nan = np.full((17, 3), np.nan, np.float32); cnt = Counter(t for d in per_frame for t in d)
    if not cnt: return np.full((len(per_frame), 17, 3), np.nan, np.float32)
    main = cnt.most_common(1)[0][0]
    return np.stack([d.get(main, nan) for d in per_frame]).astype(np.float32)

def person_skeletons(per_frame):
    """Liste de {id: (17,3)} -> {id: (T,17,3)} pour chaque personne suivie : un soignant présent longtemps ne masque pas le résident.
    Les fenêtres où une personne est trop peu présente sont écartées ensuite par make_windows."""
    nan = np.full((17, 3), np.nan, np.float32)
    return {t: np.stack([d.get(t, nan) for d in per_frame]).astype(np.float32) for t in sorted({t for d in per_frame for t in d})}

class SkeletonBuffer:
    """Flux en direct : garde les `seconds` dernières secondes ; une fois plein, `skeleton()` donne exactement une fenêtre pour make_windows."""
    def __init__(self, seconds=3.0, fps=15.0): self.buf = deque(maxlen=int(round(seconds * fps)))
    def push(self, per_frame_dict): self.buf.append(per_frame_dict)
    def full(self): return len(self.buf) == self.buf.maxlen
    def skeleton(self): return main_person_skeleton(list(self.buf))
    def skeletons(self): return person_skeletons(list(self.buf))

def extract_video(path, tracker, target_fps=15.0, src_fps=None, max_frames=None):
    """Vidéo -> dict(sk, persons, idx, fps, size, ms_pose) ; sk, idx, fps, size comme les fichiers de A4 (personne principale), persons = {id: sk} (idx = indices d'images d'origine, fps = cadence effective)."""
    import imageio.v3 as iio
    fps = float(src_fps or iio.immeta(path).get('fps') or 25); step = max(1, round(fps / target_fps))
    tracker.reset(); per, idx, t_pose, size = [], [], [], None
    for k, f in enumerate(iio.imiter(path)):
        if k % step: continue
        size = (f.shape[1], f.shape[0]); t0 = perf_counter(); per.append(tracker.step(f[..., ::-1])); t_pose.append(perf_counter() - t0); idx.append(k)
        if max_frames and len(per) >= max_frames: break
    return dict(sk=main_person_skeleton(per), persons=person_skeletons(per), idx=np.array(idx), fps=fps / step, size=size, ms_pose=1000 * float(np.median(t_pose)) if t_pose else 0.0)      # médiane : ignore le démarrage à froid
