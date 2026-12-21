"""Évaluation « un jeu jamais vu » sur des cas calculés à la main. Lancer : python tests/test_generalisation.py"""
import sys, pathlib, tempfile, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from src.evaluation import evaluate as B1
from src.evaluation.generalisation import au_seuil, charger, comparer, holm, juger, lire_evenements, seuils_hors_jeu, tableaux, tirages, verifier

T = np.arange(0, 10.5, .5) + 1.5

def leve(f, *a, **k):
    try: f(*a, **k)
    except ValueError as e: return str(e)
    raise AssertionError('aucune erreur levée')

def monde(pics, jeux='ab', n=6, sujet=None):
    """Par jeu : n vidéos de chute (5 à 6 s) et n calmes. pics(jeu, chute, k) -> P(chute) à 5 s."""
    P, g, ds, ch = [], [], {}, {}
    for j in jeux:
        for c in (1, 0):
            for k in range(n): v = f'{j}_{"chute" if c else "calme"}_{k}'; p = np.full((len(T), 6), .01); p[T == 5, 0] = pics(j, c, k); P.append(p); g += [v] * len(T); ds[v] = j; ch |= {v: [(5., 6.)]} if c else {}
    return dict(P=np.concatenate(P)[None], y=np.zeros(len(g), int), group=np.array(g), t=np.tile(T, len(P)), dataset=ds, scene=ds, unite={v: sujet(v) if sujet else v for v in ds}), ch

def sauver(**k): f = pathlib.Path(tempfile.mkdtemp()) / 'p.npz'; np.savez(f, **k); return f

def test_plusieurs_chutes_dans_une_video():
    f = pathlib.Path(tempfile.mkdtemp()) / 'e.csv'; f.write_text('video_id,start,end,fps\nv,300,330,30\nv,60,90,30\n', encoding='utf-8'); c = lire_evenements(f)['v']; assert c == [(2., 3.), (10., 11.)]
    assert juger([(2.5, 2.5)], c) == ([True, False], 0, 0) and juger([(2.5, 10.5)], c)[0] == [True, True]

def test_alarme_tardive_puis_fausse():
    c = [(5., 6.)]; assert juger([(8., 8.)], c)[1:] == (0, 1) and juger([(40., 40.)], c)[1:] == (1, 0) and juger([(2., 2.)], c)[1:] == (1, 0)

def test_fichier_sans_cadence_ou_sans_jeu_refuse():
    b = dict(P=np.full((2, 6), .1), y=[0, 0], group=['x', 'x']); assert 'dataset' in leve(charger, sauver(**b, cf=[1, 2])) and 'cadence' in leve(charger, sauver(**b, cf=[1, 2], dataset=['up', 'up']))
    d = charger(sauver(**b, cf=[18, 36], fps=[18., 18.], dataset=['up', 'up'])); assert d['t'].tolist() == [1, 2] and d['P'].shape == (1, 2, 6)
    assert 'change' in leve(charger, sauver(**b, t=[1, 2], dataset=['up', 'cauca'])) and 'manquantes' in leve(charger, sauver(**(b | dict(P=np.full((2, 6), np.nan))), t=[1, 2], dataset=['up', 'up']))

def test_le_seuil_ne_vient_jamais_du_jeu_note():
    """Les chutes montent à 0,96 dans a et à 0,62 dans b : le seuil de a doit venir de b (0,6), celui de b doit venir de a (0,95)."""
    d, ch = monde(lambda j, c, k: (.96 if j == 'a' else .62) if c else .1); X = tableaux(d, ch); s = seuils_hors_jeu(X, .0)
    assert np.allclose([X['seuils'][s['a']], X['seuils'][s['b']]], [.6, .95]); det, _ = au_seuil(X, s); assert det[X['jeu'] == 'a'].sum() == 6 and det[X['jeu'] == 'b'].sum() == 0

def test_budget_impossible_signale():
    """Une vidéo calme de b monte au-dessus de tous les seuils : pour a, rien ne tient un budget nul. Cas de Home_02, trouvé par Mohamed."""
    d, ch = monde(lambda j, c, k: .97 if c else (1. if j == 'b' and k == 0 else .1)); X = tableaux(d, ch); l, (e,) = comparer({'ref': X, 'pareil': X}, .0, n=200)
    assert l['ref']['budget_tenu'] == {'a': False, 'b': True} and np.isclose(l['ref']['touchees_ailleurs']['a'], 1 / 6) and 'budget non tenu' in e['verdict']
    assert all(comparer({'ref': X}, .2, n=200)[0]['ref']['budget_tenu'].values())

def test_grille_au_dela_de_0_999():
    d, ch = monde(lambda j, c, k: .99995 if c else .9992); X = tableaux(d, ch); l, _ = comparer({'ref': X}, .0, n=200)
    assert l['ref']['rappel'] == 1 and l['ref']['touchees'] == 0 and all(l['ref']['budget_tenu'].values())

def test_chute_sans_fenetre_comptee_ratee():
    d, ch = monde(lambda j, c, k: .97 if c else .1); ch['a_perdue'] = [(1., 2.)]; assert 'jeu inconnu' in leve(tableaux, d, ch)
    X = tableaux(d, ch, d['dataset'] | {'a_perdue': 'a'}); assert X['n'].sum() == 13 and X['det'][9].sum() == 12

def test_comparaison_et_verdict():
    d, ch = monde(lambda j, c, k: .97 if c and k < 8 else .1, n=20); m, _ = monde(lambda j, c, k: .97 if c and k < 18 else .1, n=20); A, B = tableaux(d, ch), tableaux(m, ch)
    l, (e, f) = comparer({'ref': A, 'mieux': B, 'pareil': A}, .1, n=2000); assert np.isclose(l['ref']['rappel'], .4) and np.isclose(e['rappel'], .5) and e['verdict'] == 'adopter' and len(e['gagnees']) == 20 and not e['perdues']
    assert f['rappel'] == 0 and f['p_rappel'] == 1 and f['verdict'].startswith('garder')
    _, (r,) = comparer({'ref': B, 'pire': A}, .1, n=2000); assert r['verdict'].startswith('garder') and len(r['perdues']) == 20

def test_videos_differentes_refusees():
    d, ch = monde(lambda j, c, k: .9); e, c2 = monde(lambda j, c, k: .9, n=5); assert 'mêmes vidéos' in leve(comparer, {'a': tableaux(d, ch), 'b': tableaux(e, c2)})

def test_tirage_par_sujet_et_par_jeu():
    d, ch = monde(lambda j, c, k: .9, sujet=lambda v: v[0] + v[-1]); X = tableaux(d, ch); W = tirages(X, 50); assert (W[:, X['jeu'] == 'a'].sum(1) == 12).all()
    for u in set(X['unite']): assert (W[:, X['unite'] == u].std(1) == 0).all()      # les vidéos d'un même sujet sont tirées ensemble

def test_holm(): assert np.allclose(holm([.01, .04, .03]), [.03, .06, .06])

def test_verifier_trouve_les_fuites():
    l = lambda v, d, s, r='entrainement', c='s_asseoir|se_pencher_ramasser|s_allonger_volontaire': dict(video=v, dataset=d, sujet=s, role=r, classes=c); bon = [l('1', 'a', '1'), l('2', 'b', '1'), l('3', 'c', '1', 'test_verrouille')]
    assert verifier(bon) == []; e = ' '.join(verifier(bon + [l('4', 'a', '1', 'test_verrouille')])); assert 'jeu dans' in e and 'sujet dans' in e
    assert 'identiques' in verifier(bon, {'1': 'x', '2': 'x', '3': 'y'})[0] and 'aucun test' in verifier(bon[:2])[0] and 's_allonger_volontaire' in verifier([bon[0], l('2', 'b', '1', c='s_asseoir|se_pencher_ramasser'), bon[2]])[0]

def test_memes_chiffres_que_b1():
    """Sur les vraies prédictions, à seuil égal, les deux évaluations doivent coïncider. Sauté si les données sont absentes."""
    D = ROOT / 'data' / 'processed'; f = D / 'oof_seeds_nano_vit.npz'
    if not f.exists(): print('   (données absentes : sauté)'); return
    for arch in ('GRU', 'Transformer'):
        X = tableaux(charger(f, arch), lire_evenements(D / 'events.csv'), seuils=[.5, .9]); P, y, g, t = B1.charger(f, arch)
        for s, q in enumerate((.5, .9)):
            b = B1.par_video(P, y, g, t, B1.lire_chutes(D / 'events.csv'), q); m = X['n'] > 0
            assert [v for v, k in zip(X['videos'], m) if k] == b['chutes'] and (X['det'][s][:, m] == b['detectee']).all() and ((X['fausses'][s][:, ~m] > 0) == b['touchee']).all()

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
