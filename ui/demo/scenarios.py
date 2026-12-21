"""Cas de démonstration : de vrais squelettes (Le2i, UR Fall) s'ils sont sur le poste, sinon cinq scénarios synthétiques.

Les vrais squelettes viennent de data/processed/, hors git : ils ne sont jamais publiés avec le code. Les synthétiques servent aux tests.

Épaules et hanches suivent exactement `scene()` de tests/test_decider.py : le verdict ne dépend que d'elles.
Tête, bras et jambes sont ajoutés seulement pour obtenir un bonhomme lisible à l'écran (vue de profil).
"""
import io
import json
import pathlib

import numpy as np

FPS, TORSE, TAILLE = 15.0, 50.0, (320, 240)
SOL = 100 + 1.75 * TORSE                                  # hauteur des chevilles quand la personne est debout
DEBOUT = [(0, 0, 0), (5, 0, 0)]                           # (temps, descente en troncs, angle du tronc)

SCENARIOS = {
    # mouvement choisi pour que model.onnx s'inquiète vraiment : bascule rapide vers l'avant, puis la personne se redresse, assise
    'assise': dict(nom='Assise brusque', points=DEBOUT + [(5.2, 1.2, 28), (6.7, 1.2, 28), (7.7, .5, 10), (16, .5, 10)],
                   montre="Le premier regard s'inquiète, le second annule."),
    'chute': dict(nom='Chute', points=DEBOUT + [(5.8, 1.5, 85), (16, 1.5, 85)],
                  montre='La personne tombe et reste au sol.'),
    'lit': dict(nom='Lit, descente brusque', points=DEBOUT + [(5.5, .8, 85), (16, .8, 85)],
                montre="Le système se trompe : c'est une fausse alarme à signaler."),
    'glissade': dict(nom='Glissade lente', points=[(0, 0, 0), (4, 0, 0), (9, 1.4, 60), (20, 1.4, 60)], duree=20.0,
                     montre='Le premier regard ne voit rien, le second donne l\'alerte.'),
    'pose_perdue': dict(nom='Pose perdue', points=DEBOUT + [(5.8, 1.5, 85), (16, 1.5, 85)], perdu=[(5.5, 16)],
                        montre='Le squelette disparaît pendant la descente.'),
}


RACINE = pathlib.Path(__file__).resolve().parents[2]
UR = 'ur_UR_fall_detection_dataset_cam0_rgb_'
# vraies personnes filmées, échecs compris. Le modèle les a vues à l'entraînement : elles montrent l'application, pas sa performance
REELS = {
    'reel_chute': dict(fichier='le2i_Coffee_room_02_video_53_', nom='Chute, reste au sol', montre='La personne tombe et ne bouge plus.'),
    'reel_chute_ur': dict(fichier=UR + 'fall_09_cam0_rgb', nom='Chute, autre lieu', montre='Autre pièce, autre caméra (UR Fall).'),
    'reel_releve': dict(fichier='le2i_Coffee_room_02_video_59_', nom='Chute, puis se relève', montre="Le modèle s'inquiète, le second regard annule."),
    'reel_normal': dict(fichier='le2i_Home_02_video_44_', nom='Activité normale', montre='Aucune chute : aucune alerte attendue.'),
    'reel_erreur': dict(fichier=UR + 'adl_36_cam0_rgb', nom='Fausse alarme', montre="Aucune chute, mais le système alerte : c'est une erreur."),
}


def _membre(a, b, l1, l2, sens):
    """Articulation du milieu (genou, coude) entre a et b, pour deux segments de longueur l1 et l2."""
    v = b - a
    d = np.clip(np.linalg.norm(v, axis=1), 1e-6, (l1 + l2) * .999)[:, None]
    u = v / np.maximum(np.linalg.norm(v, axis=1), 1e-6)[:, None]
    b = a + u * d
    x = (l1 ** 2 - l2 ** 2 + d ** 2) / (2 * d)
    h = np.sqrt(np.maximum(l1 ** 2 - x ** 2, 0))
    return a + u * x + sens * h * np.stack([u[:, 1], -u[:, 0]], 1), b


def squelette(points, duree=16.0, perdu=()):
    """-> (N, 17, 3), ordre COCO."""
    n = int(duree * FPS)
    t = np.arange(n) / FPS
    tp, dp, ap = np.array(points, float).T
    d = np.interp(t, tp, dp)
    a = np.radians(np.interp(t, tp, ap))
    hanche = np.stack([np.full(n, 160.), 100 + d * TORSE], 1)
    axe = np.stack([np.sin(a), -np.cos(a)], 1)                     # du bassin vers les épaules
    devant = np.stack([np.cos(a), np.sin(a)], 1)                   # direction du regard
    epaule = hanche + TORSE * axe

    sk = np.zeros((n, 17, 3), np.float32)
    sk[..., 2] = .9
    tete = epaule + .42 * TORSE * axe
    for j, av, ha in ((0, .16, 0), (1, .12, .07), (2, .1, .07), (3, 0, .03), (4, -.03, .03)):
        sk[:, j, :2] = tete + TORSE * (av * devant + ha * axe)
    sk[:, [5, 6], :2] = epaule[:, None]
    sk[:, [11, 12], :2] = hanche[:, None]

    couche = np.sin(a)[:, None]                                    # 0 debout ou assis, 1 allongé
    for cote in (0, 1):
        e = 1 - 2 * cote                                           # un peu d'écart pour distinguer les deux côtés
        main = epaule + TORSE * (-.85 * axe + (.28 + .12 * e) * devant)
        coude, main = _membre(epaule, main, .5 * TORSE, .48 * TORSE, 1)
        pied_debout = np.stack([hanche[:, 0] + TORSE * (.75 * d + .1 * e), np.full(n, SOL)], 1)
        pied_couche = hanche - axe * 1.7 * TORSE + devant * .08 * e * TORSE
        genou, pied = _membre(hanche, (1 - couche) * pied_debout + couche * pied_couche, .88 * TORSE, .88 * TORSE, 1)
        for j, p in ((7, coude), (9, main), (13, genou), (15, pied)):
            sk[:, j + cote, :2] = p
    for a0, b0 in perdu:
        sk[(t >= a0) & (t < b0)] = np.nan
    return sk


def fichier_npz(cle):
    """Scénario -> contenu d'un .npz au format du contrat (§4), prêt à envoyer à l'API."""
    s = SCENARIOS[cle]
    sk = squelette(s['points'], s.get('duree', 16.0), s.get('perdu', ()))
    b = io.BytesIO()
    np.savez_compressed(b, sk=sk, idx=np.arange(len(sk)), fps=FPS, size=TAILLE)
    return b.getvalue()


def ecrire(dossier):
    """Écrit les .npz et leur liste dans ui/public/demo : l'interface les télécharge, puis les envoie à l'API."""
    dossier.mkdir(parents=True, exist_ok=True)
    for cle in SCENARIOS:
        (dossier / f'{cle}.npz').write_bytes(fichier_npz(cle))
    _liste(dossier, SCENARIOS)


def _liste(dossier, cas, **plus):
    liste = [dict(cle=k, nom=s['nom'], montre=s['montre'], **plus) for k, s in cas.items()]
    (dossier / 'scenarios.json').write_text(json.dumps(liste, ensure_ascii=False), 'utf-8')


def ecrire_reels(dossier, source=RACINE / 'data' / 'processed' / 'skeletons'):
    """Copie les vrais squelettes. -> False, sans rien écrire, s'il en manque un."""
    if not all((source / f"{s['fichier']}.npz").exists() for s in REELS.values()):
        return False
    dossier.mkdir(parents=True, exist_ok=True)
    for cle, s in REELS.items():
        (dossier / f'{cle}.npz').write_bytes((source / f"{s['fichier']}.npz").read_bytes())
    _liste(dossier, REELS, reel=True)
    return True


if __name__ == '__main__':
    cible = pathlib.Path(__file__).resolve().parents[1] / 'public' / 'demo'
    if ecrire_reels(cible):
        print(f'{len(REELS)} cas réels écrits dans {cible}')
    else:
        ecrire(cible)
        print(f'Vrais squelettes absents : {len(SCENARIOS)} scénarios synthétiques écrits dans {cible}')
