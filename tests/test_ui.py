"""Interface B6/B7, côté Python : ajouts d'API, scénarios, textes complets. Lancer : python tests/test_ui.py

Les écrans ont leurs propres tests : cd ui, puis npm test."""
import json, re, sys, sqlite3, pathlib, tempfile, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]
for d in (ROOT, ROOT / 'tests', ROOT / 'ui'): sys.path.insert(0, str(d))
from fastapi.testclient import TestClient
from api.main import create_app
from api.store import Store
from src.pipeline import DetecteurDemo
from test_api import Horloge
from test_decider import scene
from demo.scenarios import REELS, SCENARIOS, ecrire, ecrire_reels, fichier_npz, squelette

class Client:
    """Appelle la vraie API en mémoire, par les mêmes routes que ui/src/api.js."""
    def __init__(self, app): self.http = TestClient(app)
    def get(self, chemin, code=200): r = self.http.get('/v1' + chemin); assert r.status_code == code, r.text; return r.json()
    def post(self, chemin, corps): r = self.http.post('/v1' + chemin, json=corps); assert r.status_code == 200, r.text; return r.json()
    def envoyer(self, nom, contenu, chambre=None, titre=None, code=202):
        d = {k: v for k, v in dict(chambre=chambre, titre=titre).items() if v}
        r = self.http.post('/v1/analyses', files={'fichier': (nom, contenu)}, data=d); assert r.status_code == code, r.text; return r.json().get('analysis_id')

def poste(**k):
    k.setdefault('detecteur', DetecteurDemo())          # résultats identiques que model.onnx soit présent ou non
    h = Horloge(); app = create_app(tempfile.mkdtemp(), horloge=h, boucle=False, **k); return Client(app), app, h

# --- textes ---
def test_chaque_raison_du_decider_a_sa_phrase():
    """Si B2 ajoute une raison, ce test échoue tant que la phrase n'est pas écrite."""
    src = (ROOT / 'src/decision/decider.py').read_text('utf-8').replace("\\'", '’')
    corps = src[src.index('def juger'):]
    chaines = set(re.findall(r"'([^'\n]*)'", corps)) - {'confirme', 'annule', 'calme', 'candidat', 'au_sol', 'right'}
    raisons = {c.replace('’', "'") for c in chaines if ' ' in c and c == c.strip()}
    js = (ROOT / 'ui/src/textes.js').read_text('utf-8'); table = js[js.index('RAISONS = {'):js.index('PREFIXE_ANNULEE')]
    connues = set(re.findall(r'^  "([^"]+)": \[', table, re.M)) - {'aucune descente suspecte', 'clip trop court ou personne trop peu visible'}   # celles-ci viennent de pipeline.py
    assert raisons == connues, raisons ^ connues

# --- ajouts d'API ---
def test_chambre_et_titre_facultatifs():
    c, _, _ = poste(); a = c.envoyer('s.npz', fichier_npz('chute'), ' 12 ', 'Essai')
    assert c.get(f'/analyses/{a}')['chambre'] == '12' and c.get('/analyses')[0]['titre'] == 'Essai'
    e, = c.get('/events'); assert e['chambre'] == '12' and e['titre'] == 'Essai' and c.post(f"/events/{e['id']}/ack", {'par': 'Inès'})['chambre'] == '12'
    b = c.envoyer('s.npz', fichier_npz('chute')); assert c.get(f'/analyses/{b}')['chambre'] is None                      # ancien appel
    c.envoyer('s.npz', b'x', 'a' * 81, code=422); c.envoyer('notes.txt', b'x', code=415)

def test_squelette_renvoye_avec_trous():
    c, _, _ = poste(); a = c.envoyer('s.npz', fichier_npz('pose_perdue')); s = c.get(f'/analyses/{a}/squelette')
    assert s['fps'] == 15 and s['size'] == [320, 240] and np.shape(s['points'][0]) == (17, 3)
    assert s['points'][-1][0] == [None] * 3 and s['points'][0][11][:2] == [160.0, 100.0]
    c.get('/analyses/absent/squelette', 404)
    b = c.envoyer('s.npz', b'pas un npz'); assert c.get(f'/analyses/{b}')['etat'] == 'erreur'; c.get(f'/analyses/{b}/squelette', 409)

def test_seuil_analyse_ne_change_pas_apres_coup():
    c, app, _ = poste(); a = c.envoyer('s.npz', fichier_npz('chute')); app.state.store.regler('seuil', .8)
    t = c.get(f'/analyses/{a}/timeline'); assert t['seuil_analyse'] == .5 and t['seuil'] == .8

def test_ancienne_base_conservee():
    """Une base créée avant l'ajout des colonnes garde ses lignes."""
    f = pathlib.Path(tempfile.mkdtemp()) / 'a.db'; x = sqlite3.connect(f)
    x.execute('CREATE TABLE analyses (id TEXT PRIMARY KEY, cree_le REAL, source TEXT, etat TEXT, erreur TEXT, resultat TEXT)')
    x.execute("INSERT INTO analyses VALUES ('vieux', 1, 'npz', 'en_cours', NULL, NULL)"); x.commit(); x.close()
    s = Store(f); assert s.analyse('vieux')['chambre'] is None
    s.nouvelle_analyse('neuf', 'npz', 2, '7'); assert [a['chambre'] for a in Store(f).analyses()] == ['7', None]

def test_parcours_alerte_accuse_retour():
    c, app, h = poste(); c.envoyer('s.npz', fichier_npz('chute'), '3'); h.t += 5; c.envoyer('s.npz', fichier_npz('lit'), '4')
    h.t += 56; app.state.verifier_escalades()                                   # 61 s pour la première, 56 s pour la seconde
    x, y = c.get('/events'); assert [x['alerte'], y['alerte']] == ['escaladee', 'en_attente']; ack = f"/events/{y['id']}/ack"
    assert c.post(ack, {'par': 'Inès'})['ack_par'] == 'Inès' and c.post(ack, {'par': 'Sami'})['ack_par'] == 'Inès'
    c.post(f"/events/{y['id']}/feedback", dict(verdict='fausse_alarme', commentaire='au lit'))
    assert c.get('/events?verdict=fausse_alarme')[0]['commentaire'] == 'au lit'

# --- scénarios de démonstration ---
def test_bonhomme_garde_epaules_et_hanches():
    for s in SCENARIOS.values():
        k = dict(duree=s.get('duree', 16.0), perdu=s.get('perdu', ()))
        np.testing.assert_array_equal(squelette(s['points'], **k)[:, [5, 6, 11, 12]], scene(s['points'], **k)[:, [5, 6, 11, 12]])

def test_cas_reels_copies_ou_rien():
    d = pathlib.Path(tempfile.mkdtemp()); assert not ecrire_reels(d / 'demo', d) and not (d / 'demo').exists()
    for x in REELS.values(): (d / f"{x['fichier']}.npz").write_bytes(fichier_npz('chute'))
    assert ecrire_reels(d / 'demo', d); liste = json.loads((d / 'demo' / 'scenarios.json').read_text('utf-8'))
    assert [x['cle'] for x in liste] == list(REELS) and all(x['reel'] and (d / 'demo' / f"{x['cle']}.npz").exists() for x in liste)

def test_cinq_resultats_attendus():
    attendu = dict(chute=('confirme', 'au sol, immobile'), assise=('annule', None), lit=('confirme', None),
                   glissade=('confirme', 'glissade lente : au sol et immobile'), pose_perdue=('confirme', 'squelette perdu après une descente'))
    c, _, _ = poste()
    for nom, (statut, raison) in attendu.items():
        a = c.envoyer('s.npz', fichier_npz(nom)); t = c.get(f'/analyses/{a}/timeline'); e, = t['evenements']; p = max(x['probas']['chute'] for x in t['courbe'])
        assert e['statut'] == statut and raison in (None, e['raison']), (nom, e)
        if nom == 'assise': assert p > .9
        if nom == 'glissade': assert p < .1 and not e['confiance']

def test_fichiers_de_demo_pour_l_interface():
    d = pathlib.Path(tempfile.mkdtemp()) / 'demo'; ecrire(d); liste = json.loads((d / 'scenarios.json').read_text('utf-8'))
    assert [x['cle'] for x in liste] == list(SCENARIOS) and all((d / f"{x['cle']}.npz").exists() and x['nom'] and x['montre'] for x in liste)

# --- règle des couches ---
def test_l_interface_ne_connait_que_l_api():
    """Seul api.js appelle le réseau (sauf les fichiers de démo), et rien dans ui/ n'importe src/ ou la base."""
    for f in (ROOT / 'ui' / 'src').rglob('*.js*'):
        if '.test.' in f.name or f.name == 'api.js': continue
        assert all('/demo/' in l for l in f.read_text('utf-8').splitlines() if re.search(r'\bfetch\(', l)), f
    for f in (ROOT / 'ui' / 'demo').glob('*.py'):
        assert not re.search(r'^\s*(from|import) (src|api|sqlite3)\b', f.read_text('utf-8'), re.M), f

if __name__ == '__main__':
    ko = 0
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            try: f(); print('OK', n)
            except Exception as ex: ko += 1; print('ECHEC', n, type(ex).__name__, ex)
    sys.exit(ko > 0)
