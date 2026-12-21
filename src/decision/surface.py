"""Relation personne-surface : sur quoi la personne est-elle, avant et après l'alarme ? (lit, canapé, chaise, sol)

État : branchée dans `pipeline.py` pour DÉCRIRE une alerte (zones dessinées par chambre), pas dans `decider`. Elle n'annule jamais une alerte : une chute du lit, ou sur le lit, reste une chute.

Surfaces : [{'classe': 'lit', 'polygone': [[x, y], ...], 'score': 0.9}], en pixels de l'image du squelette (format de `scene.json`).
Un fauteuil ordinaire compte comme `canape` ; `fauteuil_roulant` est réservé aux fauteuils roulants (règle fixée avec Mohamed, PR #18).
Méthode : corps couché (tronc à plus de `ANGLE_COUCHE` de la verticale) -> surface sous l'ensemble tronc, bassin et genoux ;
corps droit -> surface sous les chevilles, car le bassin d'une personne debout DEVANT un lit tombe aussi dans le polygone du lit.
Sans assez de points visibles, la réponse est « inconnu », jamais « sol ».

Limites : relation dans l'image, sans profondeur. Une personne au sol DEVANT un lit et proche de la caméra peut recouvrir le lit ;
une personne couchée dans l'axe de la caméra a un tronc vertical dans l'image et passe pour droite.
"""
import numpy as np

MEUBLES = ('lit', 'canape', 'chaise', 'fauteuil_roulant'); CLASSES = MEUBLES + ('sol',)
MIN_CONF, MIN_SCORE, PART_MIN, ANGLE_COUCHE = 0.3, 0.3, 0.6, 45.0
CORPS, CHEVILLES = [5, 6, 11, 12, 13, 14], [15, 16]      # épaules, bassin, genoux ; chevilles (COCO)


def dans_polygone(pts, poly):
    """pts (N, 2), polygone (M, 2) -> booléens (N,), par lancer de rayon."""
    p, a = np.asarray(pts, float), np.asarray(poly, float); b = np.roll(a, -1, 0); x, y = p[:, :1], p[:, 1:]
    coupe = (a[:, 1] > y) != (b[:, 1] > y); dy = b[:, 1] - a[:, 1]
    return (coupe & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / np.where(dy == 0, 1, dy) + a[:, 0])).sum(1) % 2 == 1


def valider(surfaces):
    for s in surfaces:
        if s['classe'] not in CLASSES: raise ValueError(f"classe de surface inconnue : « {s['classe']} » (attendu : {', '.join(CLASSES)})")
        if np.asarray(s['polygone'], float).ndim != 2 or np.shape(s['polygone'])[0] < 3 or np.shape(s['polygone'])[1] != 2: raise ValueError('un polygone demande au moins 3 points [x, y]')
    return [s for s in surfaces if s.get('score', 1) >= MIN_SCORE]


def adapter(zones, size):
    """Zones d'une chambre {w, h, surfaces} -> surfaces à la taille de cette vidéo. None si rien n'est dessiné ou assez sûr (`MIN_SCORE`), si la taille est
    inconnue ou si les proportions diffèrent de plus de 2 % : ce n'est alors plus la même vue, et une position serait fausse."""
    if not zones or not zones['surfaces'] or size is None: return None
    fx, fy = size[0] / zones['w'], size[1] / zones['h']
    if abs(fx / fy - 1) > .02: return None
    return [dict(s, polygone=[[round(x * fx, 1), round(y * fy, 1)] for x, y in s['polygone']]) for s in valider(zones['surfaces'])] or None


def lire_scene(scene, size):
    """Contenu de `scene.json` -> surfaces valides. `size` : (largeur, hauteur) du squelette. Une autre taille est refusée : le polygone
    tomberait à côté sans erreur visible."""
    if (scene['w'], scene['h']) != tuple(int(v) for v in size): raise ValueError(f"{scene.get('video', 'scène')} : dessinée en {scene['w']} x {scene['h']}, squelette en {int(size[0])} x {int(size[1])}")
    return valider(scene['surfaces'])


def appui(points, surfaces):
    """Une image, points (17, 3) -> (surface, posture, part des points sur cette surface). Un meuble passe avant le sol quand ils se recouvrent."""
    k = np.nan_to_num(np.asarray(points, float)); vu = k[:, 2] >= MIN_CONF; ep, ba = [j for j in (5, 6) if vu[j]], [j for j in (11, 12) if vu[j]]
    if not ep or not ba: return 'inconnu', 'inconnue', 0.0
    v = k[ep, :2].mean(0) - k[ba, :2].mean(0); couche = np.degrees(np.arctan2(abs(v[0]), -v[1])) > ANGLE_COUCHE; posture = 'couchee' if couche else 'droite'
    j = [i for i in (CORPS if couche else CHEVILLES) if vu[i]]
    if len(j) < (3 if couche else 1): return 'inconnu', posture, 0.0
    libre = np.ones(len(j), bool); parts = {}
    for c in CLASSES:      # le sol en dernier : il ne reçoit que les points hors des meubles
        m = libre & np.any([dans_polygone(k[j, :2], s['polygone']) for s in surfaces if s['classe'] == c] or [np.zeros(len(j), bool)], 0); parts[c] = m.mean(); libre &= ~m
    c = max(parts, key=parts.get); return (c, posture, float(parts[c])) if parts[c] >= PART_MIN else ('inconnu', posture, float(parts[c]))


def periode(sk, surfaces):
    """Plusieurs images -> (surface majoritaire parmi les images lisibles, posture majoritaire, part des images lisibles)."""
    r = [appui(p, surfaces) for p in sk]; s = [a[0] for a in r if a[0] != 'inconnu']; q = [a[1] for a in r if a[1] != 'inconnue']; mode = lambda l, d: max(sorted(set(l)), key=l.count) if l else d
    lisible = len(s) / max(len(r), 1); return (mode(s, 'inconnu') if lisible >= .3 else 'inconnu'), mode(q, 'inconnue'), lisible


def relation(sk, fps, surfaces, debut_s, fin_s, avant_s=2.0, apres_s=1.5):
    """Squelette (T, 17, 3) autour d'une descente [debut_s, fin_s] -> dict avant, apres, posture_apres, trajet, lisible.
    `fps` : cadence du SQUELETTE (`z['fps']`, 12,5 ou 15 aujourd'hui), pas celle de la vidéo : `sk` ne contient que les images gardées.
    Causal : utilise au plus `apres_s` secondes après la fin, soit la durée d'observation du second regard."""
    S = valider(surfaces); i = lambda t: int(np.clip(round(t * fps), 0, len(sk))); a, _, la = periode(sk[i(debut_s - avant_s):i(debut_s)], S); b, pb, lb = periode(sk[i(fin_s):i(fin_s + apres_s)], S)
    return dict(avant=a, apres=b, posture_apres=pb, trajet=f'{a} -> {b}', lisible=round(min(la, lb), 2))
