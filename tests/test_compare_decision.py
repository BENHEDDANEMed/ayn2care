"""Comparaison B2 de bout en bout sur des vidéos synthétiques. Lancer : python tests/test_compare_decision.py"""
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / 'scripts'), str(ROOT / 'tests')]
from compare_decision import choisir, comparer
from src.decision.decider import Reglages
from test_decider import CHUTE, DEBOUT, FPS, scene

PENCHE = DEBOUT + [(5.6, .4, 80), (6.2, .4, 80), (7, 0, 0), (16, 0, 0)]

def jeu():
    """2 scènes, chacune avec une chute et une personne qui se penche puis se redresse ; le modèle s'alarme dans les 4 cas."""
    P, g, t, sks, chutes = [], [], [], {}, {}
    for s in ('Home_01', 'Home_02'):
        for k, pts in (('1', CHUTE), ('2', PENCHE)):
            v = f'le2i_{s}_video_{k}_'; sks[v] = (scene(pts), FPS, (320, 240))
            if k == '1': chutes[v] = (5.0, 5.8)
            for c in np.arange(1.5, 14.6, .5): P.append([.9 if 4.5 <= c <= 6.5 else .02] + [.02] * 5); g.append(v); t.append(c)
    return np.array([P]), np.full(len(g), 5), np.array(g), np.array(t), chutes, sks

def test_second_regard_retire_les_fausses_alarmes():
    res, retenus = comparer(*jeu(), grille=[Reglages(), Reglages(angle_droit=180.0, lente_s=1e9, perdu_s=1e9)])
    avant, defaut, imbrique = (r[0] for r in res.values())
    assert (avant['detectees'], avant['fausses']) == (2, 2) and (defaut['detectees'], defaut['fausses']) == (2, 0) and (imbrique['detectees'], imbrique['fausses']) == (2, 0)
    assert all(r == [Reglages()] for r in retenus.values())

def test_choix_du_reglage():
    s = lambda d, f: dict(chutes=10, detectees=d, fausses=f); assert choisir({0: s(10, 9), 1: s(9, 3), 2: s(5, 0)}, .9) == 1 and choisir({0: s(7, 1), 1: s(8, 5)}, .9) == 1

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
