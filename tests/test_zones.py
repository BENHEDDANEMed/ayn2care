"""Zones d'une chambre : dessin, description d'une alerte, aucune influence sur le verdict. Lancer : python tests/test_zones.py"""
import json, sqlite3, sys, pathlib, tempfile, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]
for d in (ROOT, ROOT / 'tests', ROOT / 'ui'): sys.path.insert(0, str(d))
from api.main import create_app
from api.store import Store
from demo.scenarios import fichier_npz, squelette, SCENARIOS
from src.decision.surface import adapter
from src.pipeline import DetecteurDemo, analyser_personnes, analyser_squelette
from fastapi.testclient import TestClient
from test_ui import poste

q = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
LIT, SOL = dict(classe='lit', polygone=q(70, 120, 250, 170)), dict(classe='sol', polygone=q(0, 100, 320, 240))
corps = lambda *s, w=320, h=240, **k: dict(w=w, h=h, surfaces=list(s), **k)

def mettre(c, corps, chambre='4', code=200):
    r = c.http.put('/v1/zones', params={'chambre': chambre}, json=corps); assert r.status_code == code, r.text; return r.json()

def test_dessin_garde_par_chambre():
    c, _, _ = poste(); assert c.get('/zones?chambre=4')['surfaces'] == []
    mettre(c, corps(LIT, SOL), ' 4 '); assert [s['classe'] for s in c.get('/zones?chambre=4')['surfaces']] == ['lit', 'sol']
    assert c.get('/zones?chambre=5')['surfaces'] == []; mettre(c, corps()); assert c.get('/zones?chambre=4')['surfaces'] == []

def test_dessin_refuse():
    c, _, _ = poste()
    for m in (corps(dict(LIT, classe='table')), corps(dict(LIT, polygone=[[0, 0], [1, 1]])), corps(dict(LIT, polygone=q(0, 0, 321, 10))),
              corps(*[LIT] * 13), corps(LIT, w=0)): mettre(c, m, code=422)
    mettre(c, corps(LIT), '  ', 422); mettre(c, corps(LIT, analyse_id='inconnue'), code=404); assert c.get('/zones?chambre=4')['surfaces'] == []

def test_alerte_decrite_sans_changer_le_verdict():
    c, _, _ = poste(); a = c.envoyer('s.npz', fichier_npz('lit'), '4'); sans, = c.get('/events'); assert sans['surface'] is None
    mettre(c, corps(LIT, SOL)); b = c.envoyer('s.npz', fichier_npz('lit'), '4'); e = c.get('/events')[1]
    assert (e['surface']['avant'], e['surface']['apres'], e['surface']['posture_apres']) == ('sol', 'lit', 'couchee')
    for k in ('statut', 'raison', 'debut_s', 't_alerte_s', 'confiance', 'alerte'): assert e[k] == sans[k]             # l'alerte reste une alerte
    assert c.get('/events')[0]['surface'] is None and c.get(f'/analyses/{a}/timeline')['zones'] is None               # l'ancienne analyse n'est pas réécrite
    assert len(c.get(f'/analyses/{b}/timeline')['zones']) == 2
    c.envoyer('s.npz', fichier_npz('chute'), '4'); assert c.get('/events')[2]['surface']['apres'] == 'sol'

def test_dessin_sur_une_analyse_corrige_cette_analyse():
    c, _, _ = poste(); a = c.envoyer('s.npz', fichier_npz('lit'), '4'); avant, = c.get('/events')
    mettre(c, corps(LIT, SOL, analyse_id=a)); e, = c.get('/events'); assert e['surface']['apres'] == 'lit' and {**e, 'surface': None} == avant
    assert c.get(f'/analyses/{a}')['verdict'] == 'chute' and len(c.get(f'/analyses/{a}/timeline')['zones']) == 2
    mettre(c, corps(LIT, analyse_id=a), '5', 409); mettre(c, corps(LIT, w=640, h=480, analyse_id=a), code=409)
    mettre(c, corps(analyse_id=a)); assert c.get('/events')[0]['surface'] is None and c.get(f'/analyses/{a}/timeline')['zones'] is None

def test_autre_taille_ou_autre_vue():
    z = corps(LIT); assert adapter(z, (640, 480))[0]['polygone'][0] == [140, 240] and adapter(z, (640, 360)) is None
    assert adapter(z, None) is None and adapter(None, (320, 240)) is None and adapter(corps(), (320, 240)) is None
    assert adapter(dict(z, surfaces=[dict(LIT, score=.1)]), (320, 240)) is None      # rien d'assez sûr : null dans l'API, pas une liste vide

def test_plusieurs_personnes_chacune_sa_surface():
    """Le squelette d'une personne non montrée n'est pas gardé : sa description ne doit pas être recalculée avec celui d'une autre."""
    lit, chute = (squelette(SCENARIOS[k]['points']) for k in ('lit', 'chute')); chute = np.roll(chute, 75, 0); chute[:75] = chute[75]      # tombe 5 s plus tard
    r, montre = analyser_personnes({1: lit, 2: chute}, lit, 15., (320, 240), DetecteurDemo(), zones=corps(dict(LIT, polygone=q(70, 120, 250, 150)), SOL))
    assert [e['surface']['apres'] for e in r['evenements']] == ['lit', 'sol'] and sorted(e['montre'] for e in r['evenements']) == [False, True]

def test_ancienne_base():
    d = pathlib.Path(tempfile.mkdtemp()); cx = sqlite3.connect(d / 'x.db')
    cx.execute('CREATE TABLE evenements (id INTEGER PRIMARY KEY AUTOINCREMENT, analyse_id TEXT, numero INTEGER, statut TEXT, raison TEXT, debut_s REAL, fin_s REAL,'
               ' t_alerte_s REAL, confiance REAL, alerte_le REAL, ack_le REAL, ack_par TEXT, escalade_le REAL, verdict_soignant TEXT, commentaire TEXT)')
    cx.execute("INSERT INTO evenements (analyse_id, statut) VALUES ('a', 'confirme')"); cx.commit(); cx.close()
    e, = Store(d / 'x.db').evenements(); assert e['surface'] is None and e['statut'] == 'confirme'

def test_cle_exigee():
    app = create_app(tempfile.mkdtemp(), detecteur=DetecteurDemo(), boucle=False, cle='x' * 16); assert TestClient(app).get('/v1/zones?chambre=4').status_code == 401

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
