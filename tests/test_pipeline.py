"""Chaîne complète avec plusieurs personnes (squelettes synthétiques). Lancer : python tests/test_pipeline.py"""
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
import src.preprocess.pose as pose
from src.pipeline import DetecteurDemo, analyser, analyser_personnes
from test_decider import scene, CHUTE, DEBOUT, FPS

SOIGNANT = scene(DEBOUT + [(16, 0, 0)])
def resident(points=CHUTE, absent=2.0):
    """Arrive après le soignant : présent moins longtemps, donc jamais la personne principale."""
    sk = scene(points); sk[:int(absent * FPS)] = np.nan; sk[..., 0] += 60; return sk
def jouer(personnes, principale): return analyser_personnes(personnes, principale, FPS, (320, 240), DetecteurDemo())

def test_le_soignant_ne_cache_pas_la_chute_du_resident():
    r = resident(); res, montre = jouer({1: SOIGNANT, 2: r}, SOIGNANT)
    assert res['resume']['verdict'] == 'chute' and res['n_personnes'] == 2 and montre is r
    assert abs(res['resume']['debut_s'] - 5) <= 1 and max(c['probas']['chute'] for c in res['courbe']) > .5

def test_personne_ne_tombe():
    res, montre = jouer({1: SOIGNANT, 2: resident(DEBOUT + [(16, 0, 0)])}, SOIGNANT)
    assert res['resume']['verdict'] == 'pas_de_chute' and res['evenements'] == [] and montre is SOIGNANT

def test_meme_chute_vue_deux_fois_donne_une_alerte():
    res, _ = jouer({1: resident(), 2: resident()}, resident())
    assert [e['statut'] for e in res['evenements']] == ['confirme'] and res['evenements'][0]['numero'] == 0

def test_deux_chutes_eloignees_donnent_deux_alertes():
    tard = [(0, 0, 0), (11, 0, 0), (11.8, 1.5, 85), (16, 1.5, 85)]
    res, _ = jouer({1: resident(), 2: resident(tard)}, SOIGNANT)
    assert [e['statut'] for e in res['evenements']] == ['confirme'] * 2 and [e['numero'] for e in res['evenements']] == [0, 1]

def test_video_sans_personne():
    vide = np.full((150, 17, 3), np.nan, np.float32); res, _ = jouer({}, vide)
    assert res['resume']['verdict'] == 'pas_de_chute' and res['n_personnes'] == 0 and res['courbe'] == []

def test_analyser_garde_le_squelette_de_la_chute():
    r = resident(); avant = pose.extract_video
    pose.extract_video = lambda *_: dict(sk=SOIGNANT, persons={1: SOIGNANT, 2: r}, idx=np.arange(len(r)), fps=FPS, size=(320, 240), ms_pose=0.0)
    try: res, brut = analyser('v.mp4', object(), DetecteurDemo())
    finally: pose.extract_video = avant
    assert res['resume']['verdict'] == 'chute' and brut['sk'] is r

if __name__ == '__main__':
    ko = 0
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            try: f(); print('OK', n)
            except Exception as ex: ko += 1; print('ECHEC', n, type(ex).__name__, ex)
    sys.exit(ko > 0)
