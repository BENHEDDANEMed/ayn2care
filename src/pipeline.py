"""Chaîne complète (contrat §1 et §7) : vidéo ou squelette -> fenêtres -> modèle -> second regard -> résultat pour l'API.

    vidéo -> extract_video -> squelette brut -> make_windows -> FallDetector -> probas -> decider -> résultat

Ce fichier n'invente rien : il appelle les fonctions de A (`src/preprocess`, `src/model`) et de B2 (`src/decision`).
Tant que `models/model.onnx` n'est pas là, `DetecteurDemo` le remplace pour développer l'API et l'interface.
Le résultat dit toujours quel moteur a tourné (`modele.version` = "demo" ou l'empreinte du vrai modèle) :
un résultat de démonstration ne doit jamais être pris pour une mesure.
"""
import hashlib
import pathlib

import numpy as np

from src.decision.decider import Reglages, decider
from src.preprocess.windows import WIN_S, make_windows

CLASSES = ['chute', 'au_sol_apres_chute', 's_asseoir', 'se_pencher_ramasser', 's_allonger_volontaire', 'autre']
MODELE = pathlib.Path(__file__).resolve().parents[1] / 'models' / 'model.onnx'
LOT = 256                                                   # fenêtres par appel au modèle


class DetecteurDemo:
    """Faux modèle, SANS apprentissage : P(chute) monte quand le bassin descend vite dans la fenêtre.
    Il sert seulement à faire tourner l'API et l'interface ; ses chiffres ne valent rien."""
    version, sha256 = 'demo', None

    def predict_proba(self, X):
        X = np.asarray(X, np.float32)
        X = X[None] if X.ndim == 3 else X
        hanches = X[:, :, [11, 12], 1].mean(2)                  # y du bassin, en longueurs de tronc (y vers le bas)
        vitesse = np.diff(hanches, axis=1).max(1) * 32 / WIN_S  # descente la plus rapide, en troncs par seconde
        fin = hanches[:, -4:].mean(1) - hanches[:, :4].mean(1)  # combien le bassin est plus bas à la fin
        z = np.stack([4 * (vitesse - 1.0),                      # chute : descente rapide
                      3 * (fin - 1.0),                          # au sol après chute
                      2 * (0.6 - abs(fin - 0.6)) - 1,           # s'asseoir : descente moyenne
                      -1.0 * np.ones(len(X)),                   # se pencher
                      -1.0 * np.ones(len(X)),                   # s'allonger
                      np.ones(len(X))], 1)                      # autre
        e = np.exp(z - z.max(1, keepdims=True))
        return e / e.sum(1, keepdims=True)


def charger_detecteur(chemin=MODELE):
    """Le vrai modèle s'il est présent, sinon le moteur de démonstration."""
    chemin = pathlib.Path(chemin)
    if not chemin.exists():
        return DetecteurDemo()
    from src.model.detector import FallDetector
    det = FallDetector(str(chemin))
    det.sha256 = hashlib.sha256(chemin.read_bytes()).hexdigest()
    det.version = det.sha256[:12]
    return det


def _resume(evenements, courbe):
    """Verdict de la vidéo, au format de la conception (§7.4)."""
    confirmes = [e for e in evenements if e['statut'] == 'confirme']
    if not confirmes:
        annules = [e['raison'] for e in evenements]
        return dict(verdict='pas_de_chute', debut_s=None, fin_s=None, confiance=None,
                    explication=(['alerte du modèle annulée : ' + r for r in annules] or ['aucune descente suspecte']),
                    classe_la_plus_proche_sinon=None)
    e = max(confirmes, key=lambda e: e['confiance'])
    autour = [c['probas'] for c in courbe if e['debut_s'] - WIN_S / 2 <= c['t'] <= e['fin_s'] + WIN_S / 2]
    autre = None
    if autour:
        moy = {k: np.mean([p[k] for p in autour]) for k in CLASSES[2:]}   # meilleure explication « sans chute »
        autre = max(moy, key=moy.get)
    return dict(verdict='chute', debut_s=e['debut_s'], fin_s=e['fin_s'], confiance=e['confiance'],
                explication=[e['raison']], classe_la_plus_proche_sinon=autre)


def analyser_squelette(sk, fps, size=None, detecteur=None, reglages=Reglages()):
    """Squelette brut (N,17,3) en pixels -> dict(duree_s, fps, courbe, evenements, resume, modele)."""
    detecteur = detecteur or charger_detecteur()
    sk = np.asarray(sk, np.float32)
    fen = list(make_windows(sk, fps))
    courbe, evenements = [], []
    if fen:
        debut = np.array([a for a, _, _ in fen])
        centre = np.array([c for _, _, c in fen])
        X = np.stack([x for _, x, _ in fen])
        P = np.concatenate([detecteur.predict_proba(X[i:i + LOT]) for i in range(0, len(X), LOT)])
        t_centre, t_dispo = centre / fps, debut / fps + WIN_S
        evenements = decider(P, t_centre, t_dispo, sk, fps, size, reglages)
        courbe = [dict(t=round(float(tc), 2), t_dispo=round(float(td), 2),
                       probas={k: round(float(v), 4) for k, v in zip(CLASSES, p)})
                  for tc, td, p in zip(t_centre, t_dispo, P)]
    for i, e in enumerate(evenements):
        e['numero'] = i
    return dict(duree_s=round(len(sk) / fps, 2), fps=float(fps), n_fenetres=len(fen),
                couverture_squelette=round(float(np.isfinite(sk[:, :, 0]).any(1).mean()), 3) if len(sk) else 0.0,
                courbe=courbe, evenements=evenements, resume=_resume(evenements, courbe),
                modele=dict(version=detecteur.version, sha256=detecteur.sha256))


def analyser(video, tracker=None, detecteur=None, reglages=Reglages()):
    """Vidéo -> même résultat que `analyser_squelette`, plus le squelette (pour le garder au lieu de la vidéo)."""
    from src.preprocess.pose import PoseTracker, extract_video   # importé ici : ultralytics n'est utile que pour les vidéos
    r = extract_video(str(video), tracker or PoseTracker())
    res = analyser_squelette(r['sk'], r['fps'], r['size'], detecteur, reglages)
    res['ms_pose'] = round(r['ms_pose'], 1)
    return res, r
