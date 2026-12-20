"""Chaîne complète avec plusieurs personnes (squelettes synthétiques). Lancer : python tests/test_pipeline.py"""
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
import src.preprocess.pose as pose
from src.pipeline import DetecteurDemo, analyser, analyser_personnes, analyser_squelette, completer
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
    assert res['resume']['verdict'] == 'analyse_impossible' and res['n_personnes'] == 0 and res['courbe'] == []

def test_rien_analyse_ne_veut_pas_dire_pas_de_chute():
    court = scene(DEBOUT + [(16, 0, 0)])[:int(.8 * FPS)]; cache = scene(DEBOUT + [(16, 0, 0)])[:30]; cache[:20] = np.nan
    for sk in (court, cache, court[:0]):
        r = analyser_squelette(sk, FPS, None, DetecteurDemo())
        assert r['n_fenetres'] == 0 and r['complete_s'] == 0 and r['resume']['verdict'] == 'analyse_impossible', r['resume']

def test_une_personne_analysee_suffit_pour_conclure():
    vide = np.full_like(SOIGNANT, np.nan); res, montre = jouer({1: vide, 2: SOIGNANT}, vide)
    assert res['resume']['verdict'] == 'pas_de_chute' and montre is SOIGNANT

def test_clip_court_complete_au_debut():
    sk = scene(CHUTE)[int(4.4 * FPS):int(6.6 * FPS)]; n = len(sk); complet, k = completer(sk, FPS)
    assert k == 46 - n and len(complet) == 46 and (complet[:k] == sk[0]).all() and (complet[k:] == sk).all()
    sk2 = sk.copy(); sk2[:3] = np.nan; c2, _ = completer(sk2, FPS); assert (c2[:k + 3] == sk[3]).all()
    long, k = completer(scene(CHUTE), FPS); assert k == 0 and len(long) == len(scene(CHUTE))

def test_chute_dans_un_clip_court_datee_dans_le_clip():
    sk = scene(CHUTE)[int(4.4 * FPS):int(6.6 * FPS)]; r = analyser_squelette(sk, FPS, None, DetecteurDemo())
    assert r['resume']['verdict'] == 'chute' and r['complete_s'] > 0 and r['duree_s'] == round(len(sk) / FPS, 2)
    e, = r['evenements']; assert 0 <= e['debut_s'] <= e['t_alerte_s'] <= r['duree_s'] and all(0 <= c['t'] <= c['t_dispo'] <= r['duree_s'] + .01 for c in r['courbe'])

def test_analyser_garde_le_squelette_de_la_chute():
    r = resident(); avant = pose.extract_video
    pose.extract_video = lambda *_: dict(sk=SOIGNANT, persons={1: SOIGNANT, 2: r}, idx=np.arange(len(r)), fps=FPS, size=(320, 240), ms_pose=0.0)
    try: res, brut = analyser('v.mp4', object(), DetecteurDemo())
    finally: pose.extract_video = avant
    assert res['resume']['verdict'] == 'chute' and brut['sk'] is r

def test_chute_dans_la_derniere_fenetre_quelle_que_soit_la_longueur():
    class FinSeulement:
        version, sha256 = 'test', None
        def predict_proba(self, X): P = np.full((len(X), 6), .02); P[-1, 0] = .9; return P
    for n in (60, 61, 62, 68, 69, 70):              # 61 et 69 : la dernière fenêtre finit exactement sur la dernière image
        r = analyser_squelette(scene(CHUTE)[60:60 + n], FPS, None, FinSeulement())
        assert r['resume']['verdict'] == 'chute', n

if __name__ == '__main__':
    ko = 0
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            try: f(); print('OK', n)
            except Exception as ex: ko += 1; print('ECHEC', n, type(ex).__name__, ex)
    sys.exit(ko > 0)
