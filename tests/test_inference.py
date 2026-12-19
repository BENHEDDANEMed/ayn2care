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
    from src.model.detector import MODEL_PATH
    if not pathlib.Path(MODEL_PATH).exists(): return print('IGNORÉ test_model_output : models/model.onnx absent (non versionné)')
    det = FallDetector(str(ROOT / 'models' / 'model.onnx')); X = np.stack([x for _, x, _ in make_windows(fake_fall(), 15.0)])
    p = det.predict_proba(X); assert p.shape == (len(X), 6) and np.allclose(p.sum(1), 1, atol=1e-4) and np.isfinite(p).all()
    assert det.predict_proba(X[0]).shape == (1, 6)

def test_alert_gate():
    g = AlertGate(thr=.5, cooldown_s=10); assert g.update(0, .9) and not g.update(5, .95) and g.update(11, .9) and not g.update(30, .1)

def test_main_person_and_buffer():
    from src.preprocess.pose import main_person_skeleton, SkeletonBuffer
    a, b = np.ones((17, 3), np.float32), 2 * np.ones((17, 3), np.float32)
    sk = main_person_skeleton([{1: a, 2: b}, {2: b}, {}, {2: b, 1: a}])          # la personne 2 est présente 3 fois, la 1 deux fois
    assert sk.shape == (4, 17, 3) and np.isnan(sk[2]).all() and (sk[[0, 1, 3]] == 2).all()
    assert main_person_skeleton([{}, {}]).shape == (2, 17, 3) and np.isnan(main_person_skeleton([{}])).all()
    buf = SkeletonBuffer(3.0, 15.0)
    for _ in range(44): buf.push({1: a})
    assert not buf.full(); buf.push({1: a}); assert buf.full() and buf.skeleton().shape == (45, 17, 3)
    buf.push({}); assert len(buf.buf) == 45 and np.isnan(buf.skeleton()[-1]).all()
    assert len(list(make_windows(buf.skeleton() * 0 + np.nan_to_num(buf.skeleton()) + 1, 15.0))) <= 1                # une fenêtre complète = au plus une fenêtre

def test_every_person_is_evaluated():
    from src.preprocess.pose import person_skeletons, main_person_skeleton
    rng = np.random.default_rng(0); a, b = (100 * rng.random((2, 17, 3))).astype(np.float32); a[:, 2] = b[:, 2] = .9
    per = [{1: a, 2: b}] * 45 + [{1: a}] * 45                                 # soignant (1) présent plus longtemps que le résident (2)
    sk = person_skeletons(per)
    assert list(sk) == [1, 2] and (main_person_skeleton(per) == a).all()
    assert sk[2].shape == (90, 17, 3) and (sk[2][:45] == b).all() and np.isnan(sk[2][45:]).all()
    assert len(list(make_windows(sk[2], 15.0))) >= 1                          # le résident a bien des fenêtres
    assert person_skeletons([{}, {}]) == {}

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
