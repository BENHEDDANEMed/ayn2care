"""Détecteur de chute (ONNX Runtime, CPU) + filtre d'alertes minimal."""
import pathlib, numpy as np, onnxruntime as ort
MODEL_PATH = str(pathlib.Path(__file__).resolve().parents[2] / 'models' / 'model.onnx')      # indépendant du dossier de lancement
CLASSES = ['chute', 'au_sol_apres_chute', 's_asseoir', 'se_pencher_ramasser', 's_allonger_volontaire', 'autre']

class FallDetector:
    def __init__(self, path=MODEL_PATH, thr=0.5):
        self.sess = ort.InferenceSession(path, providers=['CPUExecutionProvider']); self.thr = thr
    def predict_proba(self, X):
        """X (B,32,17,3) ou (32,17,3) -> probabilités (B,6) ; la sortie du modèle est un log-probabilité, d'où le softmax."""
        X = np.asarray(X, np.float32); X = X[None] if X.ndim == 3 else X
        lo = self.sess.run(None, {'skeleton': X})[0]; e = np.exp(lo - lo.max(1, keepdims=True))
        return e / e.sum(1, keepdims=True)

class AlertGate:
    """Une alerte quand P(chute) >= seuil ; silence de `cooldown_s` ensuite (évite les alertes en rafale).
    Filtre minimal : la machine à états (chute puis immobilité au sol) est la tâche B3."""
    def __init__(self, thr=0.5, cooldown_s=10.0): self.thr, self.cooldown, self.last = thr, cooldown_s, -1e9
    def update(self, t, p_chute):
        if p_chute >= self.thr and t - self.last >= self.cooldown: self.last = t; return True
        return False
