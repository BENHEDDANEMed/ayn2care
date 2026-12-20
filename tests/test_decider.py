"""Second regard B2 sur des scénarios synthétiques. Lancer : python tests/test_decider.py"""
import sys, pathlib, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from src.decision.decider import Reglages, decider

FPS = 15.0; TORSE = 50.0

def scene(points, duree=16.0, perdu=(), tremble=0.0):
    """points = [(t, descente en torses, angle du tronc en degrés)] interpolés -> squelette (N, 17, 3)."""
    n = int(duree * FPS); t = np.arange(n) / FPS; tp, dp, ap = np.array(points, float).T
    d = np.interp(t, tp, dp) * TORSE; a = np.radians(np.interp(t, tp, ap)); sk = np.zeros((n, 17, 3), np.float32); sk[..., 2] = .9
    hip = np.stack([np.full(n, 160.), 100 + d], 1) + tremble * TORSE * np.sin(6 * t)[:, None]; sh = hip + TORSE * np.stack([np.sin(a), -np.cos(a)], 1)
    sk[..., :2] = hip[:, None]; sk[:, [5, 6], :2] = sh[:, None]
    for a0, b0 in perdu: sk[(t >= a0) & (t < b0)] = np.nan
    return sk

def jouer(sk, pics=(), reglages=None, coupe=None):
    """pics = [(t0, t1, p)] : P(chute) = p pour les fenêtres centrées dans [t0, t1]."""
    if coupe: sk = sk[:int(coupe * FPS)]
    c = np.arange(1.5, len(sk) / FPS - 1.5 + 1e-6, .5); P = np.full((len(c), 6), .02)
    for a, b, p in pics: P[(c >= a) & (c <= b), 0] = p
    # une fenêtre à moitié vide n'est pas prédite (règle MIN_PRESENT de make_windows)
    ok = np.array([np.isfinite(sk[int((x - 1.5) * FPS):int((x + 1.5) * FPS), 0, 0]).mean() >= .5 for x in c], bool)
    return decider(P[ok], c[ok], c[ok] + 1.5, sk, FPS, (320, 240), reglages or Reglages())

statuts = lambda ev: [e['statut'] for e in ev]
DEBOUT = [(0, 0, 0), (5, 0, 0)]
CHUTE = DEBOUT + [(5.8, 1.5, 85), (16, 1.5, 85)]

def test_chute_confirmee():
    e, = jouer(scene(CHUTE), [(4.5, 6.5, .9)]); assert e['statut'] == 'confirme' and 'au sol' in e['raison'] and abs(e['debut_s'] - 5) <= 1 and 6 <= e['t_alerte_s'] <= 9

def test_se_pencher_annule():
    e, = jouer(scene(DEBOUT + [(5.6, .4, 80), (6.5, .4, 80), (7.2, 0, 0), (16, 0, 0)]), [(4.5, 6.5, .8)]); assert e['statut'] == 'annule' and 'relevée' in e['raison']

def test_s_asseoir_annule():
    e, = jouer(scene(DEBOUT + [(5.6, .7, 10), (16, .7, 10)]), [(4.5, 6, .8)]); assert e['statut'] == 'annule'

def test_allongee_a_hauteur_de_lit_est_confirmee():
    """Choix assumé : rien ne distingue un lit du sol, et annuler ici supprimait de vraies chutes (docs/RESULTATS_B.md)."""
    for p in (.7, .97):
        e, = jouer(scene(DEBOUT + [(5.7, .7, 85), (16, .7, 85)]), [(4.5, 6.5, p)]); assert e['statut'] == 'confirme' and 'redresse' in e['raison']

def test_allongee_sans_alarme_du_modele_ne_sonne_pas():
    assert jouer(scene(DEBOUT + [(7, .7, 85), (16, .7, 85)])) == []

def test_squelette_perdu_sans_descente_visible_reste_confirmee():
    e, = jouer(scene([(0, 0, 0), (16, 0, 0)], perdu=[(5.2, 16)]), [(4.5, 6, .9)]); assert e['statut'] == 'confirme' and 'pendant l\'alarme' in e['raison']

def test_chute_puis_releve_est_annulee():
    """EF2 : relevée AVANT la fin de la confirmation. Encore à moitié penchée à cet instant, elle déclenche une alerte."""
    e, = jouer(scene(DEBOUT + [(5.8, 1.5, 85), (6.2, 1.5, 85), (7.2, 0, 0), (16, 0, 0)]), [(4.5, 6, .9)]); assert e['statut'] == 'annule' and 'relevée' in e['raison']

def test_fausse_alarme_ne_masque_pas_la_vraie_chute():
    s = scene([(0, 0, 0), (4, 0, 0), (4.5, .4, 70), (5, .4, 70), (5.5, 0, 0), (10, 0, 0), (10.8, 1.5, 85), (18, 1.5, 85)], 18)
    assert statuts(jouer(s, [(4, 5, .8), (9.5, 11.5, .95)])) == ['annule', 'confirme']

def test_glissade_lente_sans_premier_regard():
    e, = jouer(scene([(0, 0, 0), (4, 0, 0), (9, 1.4, 60), (20, 1.4, 60)], 20)); assert e['statut'] == 'confirme' and 'lente' in e['raison']

def test_squelette_perdu_pendant_la_chute():
    e, = jouer(scene(CHUTE, perdu=[(5.5, 16)])); assert e['statut'] == 'confirme' and 'perdu' in e['raison']

def test_sortie_de_piece_debout_sans_alerte():
    assert jouer(scene([(0, 0, 0), (16, 0, 0)], perdu=[(8, 16)])) == []

def test_une_seule_alerte_tant_que_la_personne_reste_au_sol():
    assert statuts(jouer(scene(CHUTE), [(4.5, 6.5, .9), (9, 10, .9), (12, 13, .9)])) == ['confirme']

def test_descente_peu_visible_une_seule_alerte():
    """Cas signalé par Mohamed (Coffee_room_01, vidéo 1) : tronc à 75°, descente mesurée de 0,45 seulement."""
    e, = jouer(scene(DEBOUT + [(5.7, .45, 75), (16, .45, 75)]), [(4.5, 6.5, 1.0), (8.5, 10, .95)]); assert e['statut'] == 'confirme'

def test_clip_reel_coffee_room_01_video_1():
    """Même cas sur le vrai squelette. Données et modèle hors git : sans eux, le test est sauté."""
    f, m = ROOT / 'data/processed/skeletons/le2i_Coffee_room_01_video_1_.npz', ROOT / 'models/model.onnx'
    if not (f.exists() and m.exists()): print('SAUTE (données ou modèle absents)'); return
    from src.pipeline import analyser_squelette, charger_detecteur
    with np.load(f) as d: r = analyser_squelette(d['sk'], float(d['fps']), tuple(d['size']), charger_detecteur(m))
    assert r['resume']['verdict'] == 'chute' and abs(r['resume']['debut_s'] - 48 / 25) <= 1 and len(r['evenements']) == 1

def test_calme_et_vide():
    assert jouer(scene([(0, 0, 0), (16, 0, 0)])) == [] and jouer(np.full((90, 17, 3), np.nan, np.float32)) == []
    assert decider(np.zeros((0, 6)), np.zeros(0), np.zeros(0), np.zeros((0, 17, 3)), FPS, (320, 240)) == []

def test_bouge_au_sol_reste_confirmee():
    assert statuts(jouer(scene(CHUTE, tremble=.12), [(4.5, 6.5, .9)])) == ['confirme']

def test_causalite():
    """Couper la vidéo après une alerte ne change pas cette alerte : rien n'utilise le futur."""
    s = scene(CHUTE); p = [(4.5, 6.5, .9)]; e, = jouer(s, p); coupe, = jouer(s, p, coupe=e['t_alerte_s'] + .2); assert coupe == e

if __name__ == '__main__':
    ko = 0
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            try: f(); print('OK', n)
            except Exception as ex: ko += 1; print('ECHEC', n, type(ex).__name__, ex)
    sys.exit(ko > 0)
