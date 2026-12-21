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

from src.decision.decider import Reglages, decider, signaux
from src.decision.surface import adapter, relation
from src.preprocess.windows import MIN_PRESENT, WIN_S, make_windows
from src.suivi import SuiviRecolle

CLASSES = ['chute', 'au_sol_apres_chute', 's_asseoir', 'se_pencher_ramasser', 's_allonger_volontaire', 'autre']
MODELE = pathlib.Path(__file__).resolve().parents[1] / 'models' / 'model.onnx'
LOT = 256                                                   # fenêtres par appel au modèle
FUSION_S = 3.0                                              # deux alertes plus proches que cela = le même incident (hypothèse)
DUREE_MIN_S = 1.0                                            # en dessous, trop peu d'images pour conclure (hypothèse)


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


def completer(sk, fps):
    """Clip plus court qu'une fenêtre -> (squelette complété au DÉBUT, nombre d'images ajoutées).
    On répète la première pose visible, comme si la personne était restée immobile avant le clip : la fin, où se passe la
    chute, n'est pas touchée. Mesures : docs/B3_erreurs.md. Clip trop court ou personne trop peu visible : rien n'est ajouté."""
    n, w = len(sk), int(np.ceil(WIN_S * fps)) + 1              # + 1 : le second regard lit la fenêtre à l'image qui suit sa fin
    vu = np.isfinite(sk[:, :, 0]).sum(1) >= 8
    if n >= w or n < DUREE_MIN_S * fps or vu.mean() < MIN_PRESENT:
        return sk, 0
    k, j = w - n, int(vu.argmax())
    out = np.concatenate([np.repeat(sk[j:j + 1], k, 0), sk])
    out[:k + j] = sk[j]
    return out, k


def mesures(sk, fps, reglages=Reglages()):
    """Ce que le second regard mesure à chaque image (None si inconnu), pour l'expliquer dans l'interface. Ne décide rien."""
    complet, ajout = completer(np.asarray(sk, np.float32), fps)
    y, ref, tronc, angle, immobile = (s[ajout:] for s in signaux(complet, fps, reglages))
    vu = np.isfinite(y)
    propre = lambda v: [round(float(x), 2) if np.isfinite(x) else None for x in v]
    return dict(angle=propre(angle), descente=propre((y - ref) / tronc), immobile=[bool(i) if v else None for i, v in zip(immobile, vu)],
                regles={k: getattr(reglages, k) for k in ('angle_droit', 'descente_sol', 'confirmation_s')})


def _resume(evenements, courbe, analysable=True):
    """Verdict de la vidéo, au format de la conception (§7.4). Sans aucune fenêtre, on ne dit jamais « pas de chute »."""
    confirmes = [e for e in evenements if e['statut'] == 'confirme']
    if not confirmes and not analysable:
        return dict(verdict='analyse_impossible', debut_s=None, fin_s=None, confiance=None,
                    explication=['clip trop court ou personne trop peu visible'], classe_la_plus_proche_sinon=None)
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


def analyser_squelette(sk, fps, size=None, detecteur=None, reglages=Reglages(), zones=None):
    """Squelette brut (N,17,3) en pixels -> dict(duree_s, fps, courbe, evenements, resume, modele, zones).
    `zones` de la chambre : ajoute `surface` à chaque événement, une description qui ne change aucun verdict."""
    detecteur = detecteur or charger_detecteur()
    sk = np.asarray(sk, np.float32)
    complet, ajout = completer(sk, fps)
    fen, avance = list(make_windows(complet, fps)), ajout / fps
    courbe, evenements = [], []
    if fen:
        debut = np.array([a for a, _, _ in fen])
        centre = np.array([c for _, _, c in fen])
        X = np.stack([x for _, x, _ in fen])
        P = np.concatenate([detecteur.predict_proba(X[i:i + LOT]) for i in range(0, len(X), LOT)])
        # au plus l'instant de la dernière image : sinon le second regard s'arrête avant de lire la dernière fenêtre
        t_centre, t_dispo = centre / fps, np.minimum(debut / fps + WIN_S, (len(complet) - 1) / fps)
        evenements = decider(P, t_centre, t_dispo, complet, fps, size, reglages)
        for e in evenements:                                    # retour au temps du clip envoyé
            e.update({k: round(max(0.0, e[k] - avance), 2) for k in ('debut_s', 'fin_s', 't_alerte_s')})
        courbe = [dict(t=round(max(0.0, float(tc) - avance), 2), t_dispo=round(float(td) - avance, 2),
                       probas={k: round(float(v), 4) for k, v in zip(CLASSES, p)})
                  for tc, td, p in zip(t_centre, t_dispo, P)]
    surfaces = adapter(zones, size)
    for i, e in enumerate(evenements):
        e.update(numero=i, montre=True, surface=surfaces and relation(sk, fps, surfaces, e['debut_s'], e['fin_s']))
    return dict(duree_s=round(len(sk) / fps, 2), fps=float(fps), n_fenetres=len(fen), complete_s=round(avance, 2),
                couverture_squelette=round(float(np.isfinite(sk[:, :, 0]).any(1).mean()), 3) if len(sk) else 0.0,
                courbe=courbe, evenements=evenements, resume=_resume(evenements, courbe, bool(fen)), zones=surfaces,
                modele=dict(version=detecteur.version, sha256=detecteur.sha256))


def analyser_personnes(personnes, principale, fps, size=None, detecteur=None, reglages=Reglages(), zones=None):
    """{id: squelette} -> (résultat, squelette à montrer). Chaque personne est analysée seule, puis les événements sont réunis.

    Pourquoi : avec une seule personne analysée, un soignant présent plus longtemps cachait la chute du résident.
    Courbe et squelette montrés : la personne de l'alerte la plus sûre, sinon la personne principale.
    Deux alertes à moins de FUSION_S : une seule, la plus sûre. Le suivi peut donner deux identifiants à la même
    personne pendant une chute, et le soignant ne se déplace qu'une fois."""
    detecteur = detecteur or charger_detecteur()
    # d'abord la personne de l'alerte la plus sûre ; sans alerte, une personne analysée passe avant une personne qui ne l'est pas
    sur = lambda r: (max((e['confiance'] for e in r['evenements'] if e['statut'] == 'confirme'), default=-1.0), r['n_fenetres'] > 0)
    res, montre = analyser_squelette(principale, fps, size, detecteur, reglages, zones), principale
    evenements = [] if personnes else res['evenements']
    for sk in personnes.values():
        r = analyser_squelette(sk, fps, size, detecteur, reglages, zones)
        evenements = evenements + r['evenements']
        if sur(r) > sur(res):
            res, montre = r, sk
    gardes = []
    for e in sorted(evenements, key=lambda e: (e['statut'] != 'confirme', -e['confiance'])):
        if not any(g['statut'] == e['statut'] and abs(g['debut_s'] - e['debut_s']) < FUSION_S for g in gardes):
            gardes.append(e)
    gardes.sort(key=lambda e: e['t_alerte_s'])
    cle = lambda e: (e['debut_s'], e['t_alerte_s'], e['confiance'])
    vus = {cle(e) for e in res['evenements']}               # seul le squelette montré est gardé : lui seul peut être relu plus tard
    for i, e in enumerate(gardes):
        e.update(numero=i, montre=cle(e) in vus)
    res.update(evenements=gardes, resume=_resume(gardes, res['courbe'], res['n_fenetres'] > 0), n_personnes=len(personnes))
    return res, montre


def analyser(video, tracker=None, detecteur=None, reglages=Reglages(), zones=None):
    """Vidéo -> même résultat que `analyser_squelette`, plus le squelette montré (pour le garder au lieu de la vidéo)."""
    from src.preprocess.pose import PoseTracker, extract_video   # importé ici : ultralytics n'est utile que pour les vidéos
    r = extract_video(str(video), SuiviRecolle(tracker or PoseTracker()))
    res, r['sk'] = analyser_personnes(r['persons'], r['sk'], r['fps'], r['size'], detecteur, reglages, zones)
    res['ms_pose'] = round(r['ms_pose'], 1)
    return res, r
