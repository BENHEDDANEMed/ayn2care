"""Vérifie le chemin complet squelette -> fenêtre -> modèle ONNX -> probabilités -> alerte. Lancer : python tests/test_inference.py"""
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from src.preprocess.windows import make_windows, T_OUT
from src.model.detector import FallDetector, AlertGate

def fake_fall(fps=15.0, T=120):
    """Personne debout puis chute entre les images 40 et 55, puis au sol ; deux petits trous (comblés par le prétraitement)."""
    sk = np.zeros((T, 17, 3), np.float32); sk[..., 2] = .9
    for t in range(T):
        d = 70 * np.clip((t - 40) / 15, 0, 1); sk[t, :, :2] = [160, 200 + d]; sk[t, 0, :2] = [160, 80 + d]
        sk[t, [5, 6], :2] = [[150, 100 + d], [170, 100 + d]]; sk[t, [11, 12], :2] = [[150, 150 + d], [170, 150 + d]]
    sk[60:64] = np.nan; return sk

def test_windows_shape():
    w = list(make_windows(fake_fall(), 15.0)); assert w and all(x.shape == (T_OUT, 17, 3) and np.isfinite(x).all() for _, x, _ in w)

def test_model_output():
    det = FallDetector(str(ROOT / 'models' / 'model.onnx')); X = np.stack([x for _, x, _ in make_windows(fake_fall(), 15.0)])
    p = det.predict_proba(X); assert p.shape == (len(X), 6) and np.allclose(p.sum(1), 1, atol=1e-4) and np.isfinite(p).all()
    assert det.predict_proba(X[0]).shape == (1, 6)

def test_alert_gate():
    g = AlertGate(thr=.5, cooldown_s=10); assert g.update(0, .9) and not g.update(5, .95) and g.update(11, .9) and not g.update(30, .1)

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
