"""Relation personne-surface sur des scènes simulées. Lancer : python tests/test_surface.py"""
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from src.decision.surface import appui, dans_polygone, lire_scene, relation, valider

LIT = dict(classe='lit', polygone=[[20, 120], [160, 120], [160, 170], [20, 170]], score=.9)
SOL = dict(classe='sol', polygone=[[0, 110], [320, 110], [320, 240], [0, 240]], score=.9)      # recouvre le lit, comme un masque grossier
S = [LIT, SOL]; FPS = 15

def corps(x, y, couche):
    """Bassin en (x, y) ; tronc, cuisse et jambe de 40 pixels. Debout : vers le bas. Couché : à l'horizontale."""
    p = np.zeros((17, 3)); p[:, 2] = .9; u = np.array([1., 0]) if couche else np.array([0, 1.])
    for j, d in (([5, 6], -40), ([11, 12], 0), ([13, 14], 40), ([15, 16], 80)): p[j, :2] = np.array([x, y]) + d * u
    return p

suite = lambda *l: np.concatenate([np.repeat(corps(*c)[None], int(s * FPS), 0) for s, c in l])

def test_polygone():
    assert dans_polygone([[50, 150], [10, 150], [161, 150]], LIT['polygone']).tolist() == [True, False, False]
    L = [[0, 0], [10, 0], [10, 10], [5, 10], [5, 5], [0, 5]]; assert dans_polygone([[2, 2], [2, 8], [8, 8]], L).tolist() == [True, False, True]      # forme en L

def test_couche_sur_le_lit_ou_au_sol():
    assert appui(corps(80, 145, True), S)[:2] == ('lit', 'couchee') and appui(corps(200, 210, True), S)[:2] == ('sol', 'couchee')

def test_debout_devant_le_lit_est_au_sol():
    """Bassin dans le polygone du lit, chevilles au sol : la personne n'est pas sur le lit."""
    p = corps(80, 130, False); assert dans_polygone(p[[11], :2], LIT['polygone'])[0] and appui(p, S)[:2] == ('sol', 'droite')

def test_rien_n_est_invente():
    p = corps(80, 145, True); p[[5, 6], 2] = 0; assert appui(p, S)[0] == 'inconnu'                      # épaules cachées
    assert appui(corps(80, 145, True), [])[0] == 'inconnu' and appui(np.full((17, 3), np.nan), S)[0] == 'inconnu'
    assert appui(corps(80, 145, True), valider([dict(LIT, score=.1)]))[0] == 'inconnu'

def test_a_cheval_entre_deux_surfaces():
    p = corps(161, 145, True); assert appui(p, S)[0] == 'sol'                                          # 4 points sur 6 au sol
    p[11, 0] = 150; assert appui(p, S)[::2] == ('inconnu', .5)                                        # 3 et 3 : on ne tranche pas

def test_trajets():
    t = lambda sk: relation(sk, FPS, S, 3, 3.5)['trajet']
    assert t(suite((3.5, (200, 130, False)), (2, (200, 210, True)))) == 'sol -> sol'                      # chute debout
    assert t(suite((3.5, (80, 145, True)), (2, (220, 210, True)))) == 'lit -> sol'                        # tombe du lit : à ne jamais taire
    assert t(suite((3.5, (200, 130, False)), (2, (80, 145, True)))) == 'sol -> lit'

def test_causal():
    sk = suite((3.5, (200, 130, False)), (2, (200, 210, True)), (5, (80, 145, True))); assert relation(sk, FPS, S, 3, 3.5) == relation(sk[:int(5 * FPS)], FPS, S, 3, 3.5)

def test_personne_perdue():
    sk = suite((3.5, (200, 130, False)), (2, (200, 210, True))); sk[int(3.5 * FPS):] = np.nan; r = relation(sk, FPS, S, 3, 3.5); assert r['apres'] == 'inconnu' and r['lisible'] == 0

def test_format_refuse():
    for mauvais in (dict(classe='table', polygone=LIT['polygone']), dict(classe='lit', polygone=[[0, 0], [1, 1]])):
        try: valider([mauvais])
        except ValueError: continue
        raise AssertionError(mauvais)

def test_taille_de_la_scene_verifiee():
    sc = dict(video='v', w=320, h=240, surfaces=S); assert lire_scene(sc, np.array([320, 240])) == S
    try: lire_scene(sc, (640, 480))
    except ValueError as e: assert '640' in str(e); return
    raise AssertionError('taille différente acceptée')

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
