"""Métriques B1 vérifiées sur des cas calculés à la main. Lancer : python tests/test_evaluate.py"""
import sys, pathlib, tempfile, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from src.evaluation.evaluate import alarmes, charger, confusion, evaluer, intervalle, lire_chutes, par_video

T = np.arange(0, 10.5, .5) + 1.5                     # 21 centres : 1,5 s à 11,5 s, soit 13 s de vidéo
CHUTE = 'le2i_Home_01_video_1_'; CALME = 'le2i_Home_02_video_2_'

def cas(actives, video=CHUTE, chutes={CHUTE: (5.0, 6.0)}, seuil=.5, videos=None):
    P = np.full((len(T), 6), .02); P[np.isin(T, actives), 0] = .9
    return evaluer(P, np.full(len(T), 5), np.array([video] * len(T)), T, chutes, seuil, videos)

def test_chute_detectee_et_datee():
    r = cas([4.5, 5.0, 5.5]); assert (r['chutes'], r['detectees'], r['datees'], r['fausses']) == (1, 1, 1, 0)
    assert np.isclose(r['erreur_instant_s'], 0) and np.isclose(r['delai_s'], 0)      # première prédiction disponible à 4,5 + 1,5 = 6 s = fin
    assert np.isclose(r['heures'], 13 / 3600)

def test_detectee_mais_mal_datee():
    r = cas([6.5, 7.0]); assert r['detectees'] == 1 and r['datees'] == 0 and np.isclose(r['erreur_instant_s'], 1.75) and np.isclose(r['delai_s'], 2.0)

def test_alarme_avant_chute_est_fausse():
    r = cas([2.0]); assert (r['detectees'], r['fausses'], r['ratees']) == (0, 1, [CHUTE])

def test_alarme_tardive_ni_detection_ni_fausse():
    r = cas([9.0]); assert (r['detectees'], r['fausses'], r['tardives']) == (0, 0, 1)

def test_video_sans_chute():
    r = cas([2.0, 2.5, 8.0], video=CALME, chutes={}); assert (r['fausses'], r['videos_fausse_alarme'], r['videos_sans_chute']) == (2, 1, 1)

def test_chute_sans_fenetre_compte_comme_ratee():
    r = cas([5.0], chutes={CHUTE: (5., 6.), 'le2i_Home_01_video_5_': (3., 4.)})
    assert (r['chutes'], r['detectees'], r['sans_fenetre']) == (2, 1, 1) and r['rappel'] == .5

def test_chute_non_datee_exclue():
    r = cas([5.0], video='ur_x_fall_07_cam0_rgb', chutes={}); assert r['exclues'] == 1 and r['fausses'] == 0 and r['videos_sans_chute'] == 0

def test_trou_separe_deux_alarmes():
    assert len(alarmes(np.array([1., 1.5, 4., 4.5]), np.full(4, .9), .5)) == 2 and alarmes(np.array([]), np.array([]), .5) == []

def test_decisions_remplacent_le_seuil():
    e = lambda d, a, s: dict(debut_s=d, t_alerte_s=a, confiance=.9, statut=s); P = np.full((len(T), 6), .9); g = np.array([CHUTE] * len(T))
    f = lambda ev: evaluer(P, np.full(len(T), 5), g, T, {CHUTE: (5., 6.)}, .5, decisions={CHUTE: ev})
    r = f([e(1., 3., 'annule'), e(5.2, 8., 'confirme')]); assert (r['detectees'], r['datees'], r['fausses']) == (1, 1, 0) and np.isclose(r['delai_s'], 2)
    assert f([e(5.2, 8., 'annule')])['detectees'] == 0 and f([e(1., 3., 'confirme')])['fausses'] == 1

def test_precision_et_f1():
    r = cas([2.0, 5.0]); assert (r['detectees'], r['fausses']) == (1, 1) and r['precision'] == .5 and np.isclose(r['f1'], 2 / 3)
    r = cas([], chutes={CHUTE: (5., 6.)}); assert r['precision'] == 0 and r['f1'] == 0

def test_par_video_et_intervalle():
    P = np.full((2, len(T) * 2, 6), .02); g = np.repeat([CHUTE, CALME], len(T)); t = np.tile(T, 2); P[0, np.where(g == CHUTE)[0][7], 0] = .9; P[1, -1, 0] = .9
    v = par_video(P, np.full(len(g), 5), g, t, {CHUTE: (5., 6.)}, .5)
    assert v['detectee'].tolist() == [[1], [0]] and v['touchee'].tolist() == [[0], [1]] and v['chutes'] == [CHUTE] and v['sans_chute'] == [CALME]
    a, b = intervalle([[1, 1, 1, 0] * 10]); assert .55 < a < .75 < b < .9 and intervalle([[1.] * 5]) == (1., 1.)

def test_confusion():
    m = confusion([0, 0, 2], [0, 2, 2]); assert m[0, 0] == 1 and m[0, 2] == 1 and m[2, 2] == 1 and m.sum() == 3

def test_fichiers():
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); (d / 'events.csv').write_text('video_id,source,start,end,fps,methode\na,le2i,50,75,25,annotation\n', encoding='utf-8')
        assert lire_chutes(d / 'events.csv') == {'a': (2.0, 3.0)}
        np.savez(d / 'o.npz', GRU=np.full((3, 2, 6), 1 / 6), y=[0, 5], group=[CHUTE, 'ur_adl_01'], cf=[50, 60])
        P, y, g, t = charger(d / 'o.npz', 'GRU'); assert P.shape == (3, 2, 6) and np.allclose(t, [2, 2])

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
