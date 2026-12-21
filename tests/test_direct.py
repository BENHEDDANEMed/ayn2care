"""Détection en direct, suivi recollé, changement de modèle à chaud. Lancer : python tests/test_direct.py"""
import io, os, sys, json, pathlib, shutil, tempfile, time, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]
for d in (ROOT, ROOT / 'tests', ROOT / 'ui', ROOT / 'scripts'): sys.path.insert(0, str(d))
from fastapi.testclient import TestClient
from PIL import Image
from api.main import SILENCE_S, create_app
from src.direct import FPS, Seance
from src.model.vivant import ModeleVivant
from src.pipeline import DetecteurDemo, analyser_squelette, charger_detecteur
from src.suivi import SuiviRecolle
from test_api import Horloge
from test_decider import scene, CHUTE, DEBOUT
from test_zones import LIT, SOL, corps

IMAGE = np.zeros((240, 320, 3), np.uint8)
def jpeg(w=320, h=240): b = io.BytesIO(); Image.new('RGB', (w, h)).save(b, 'JPEG'); return b.getvalue()
RELEVE = CHUTE[:-1] + [(9, 1.5, 85), (10, 0, 0), (13, 0, 0), (13.8, 1.5, 85), (20, 1.5, 85)]

class Suivi:
    """Remplace YOLO : rejoue des squelettes. `ids(k)` change l'identifiant, `absent` cache la personne."""
    def __init__(self, *sks, ids=lambda k, i: i + 1): self.sks, self.ids, self.k = sks, ids, 0
    def reset(self): self.k = 0
    def step(self, image):
        k, self.k = self.k, self.k + 1
        return {self.ids(k, i): s[k].copy() for i, s in enumerate(self.sks) if k < len(s) and np.isfinite(s[k, 0, 0])}

def jouer(*sks, fps=FPS, seance=None, duree=None, **k):
    """-> (séance, [(t, états)], événements). fps : cadence des images reçues."""
    s = seance or Seance(Suivi(*[x[np.round(np.arange(0, len(x) - 1, FPS / fps)).astype(int)] for x in sks], **k), DetecteurDemo()); etats, ev = [], []
    for i in range(int((duree or len(sks[0]) / FPS) * fps) - 2):
        o, n = s.image(i / fps, IMAGE); etats.append((o['t'], [p['etat'] for p in o['personnes']])); ev += [(o['t'], e) for e in n]
    return s, etats, ev

def test_direct_et_fichier_donnent_le_meme_verdict():
    for points in (CHUTE, DEBOUT + [(16, 0, 0)], DEBOUT + [(5.6, .7, 10), (16, .7, 10)]):
        sk = scene(points); f = analyser_squelette(sk, FPS, (320, 240), DetecteurDemo()); s, _, _ = jouer(sk); r, _, _ = s.terminer()
        assert r['resume']['verdict'] == f['resume']['verdict'] and [e['statut'] for e in r['evenements']] == [e['statut'] for e in f['evenements']]
        for a, b in zip(r['evenements'], f['evenements']): assert abs(a['debut_s'] - b['debut_s']) <= .5 and a['raison'] == b['raison']

def test_etapes_dans_l_ordre_et_une_seule_alerte():
    s, etats, ev = jouer(scene(CHUTE, duree=40)); suite = [e[1][0] for e in etats]; vus = [x for i, x in enumerate(suite) if not i or suite[i - 1] != x]
    assert [x for x in vus if x != 'descente'] == ['calme', 'verification', 'alerte'], vus      # DetecteurDemo réagit parfois avant le signe immédiat
    assert len(ev) == 1; t, e = ev[0]; assert e['statut'] == 'confirme' and e['t_alerte_s'] <= t <= e['t_alerte_s'] + .6 and t < 10      # signalée dès que décidée, puis plus jamais

class Muet:
    version, sha256 = 'test', None
    def predict_proba(self, X): P = np.full((len(X), 6), .02); P[:, 5] = .9; return P

def test_descente_rapide_affichee_tout_de_suite_sans_alerte():
    f = lambda points: next((t for t, e in jouer(None, seance=Seance(Suivi(scene(points)), Muet()), duree=8)[1] if e == ['descente']), None)
    assert 5 < f(CHUTE) < 6 and f(DEBOUT + [(9, 1.5, 85), (16, 1.5, 85)]) is None      # chute de 0,8 s ; descente lente de 4 s

def test_deuxieme_chute_apres_s_etre_releve():
    _, _, ev = jouer(scene(RELEVE, duree=20)); assert [e['statut'] for _, e in ev] == ['confirme', 'confirme'] and ev[1][1]['debut_s'] - ev[0][1]['debut_s'] > 6

def test_cadence_lente_ou_irreguliere():
    for fps in (6, 10, 25):
        _, _, ev = jouer(scene(CHUTE), fps=fps); assert len(ev) == 1 and abs(ev[0][1]['debut_s'] - 5) <= 1.2, (fps, ev)

def test_un_long_trou_n_invente_pas_de_mouvement():
    s = Seance(Suivi(scene(DEBOUT + [(16, 0, 0)])), DetecteurDemo()); s.image(0, IMAGE); s.image(3, IMAGE); p, = s.gens.values()
    assert np.isnan(np.stack(p.sk)[1:-1, 0, 0]).all()

def test_deux_personnes():
    s, _, ev = jouer(scene(DEBOUT + [(16, 0, 0)]), scene(CHUTE) + np.array([90, 0, 0], np.float32)); assert len(ev) == 1
    r, sk, _ = s.terminer(); assert r['n_personnes'] == 2 and np.nanmax(sk[..., 0]) > 230 and r['evenements'][0]['montre']      # le squelette gardé est celui de la chute

def test_images_refusees():
    s = Seance(Suivi(scene(CHUTE)), DetecteurDemo()); s.image(0, IMAGE); s.image(.1, IMAGE)
    for t, im in ((.1, IMAGE), (.2, np.zeros((320, 240, 3), np.uint8))):
        try: s.image(t, im)
        except ValueError: continue
        raise AssertionError(t)

def test_sans_personne():
    s, etats, ev = jouer(np.full((90, 17, 3), np.nan, np.float32)); r, sk, _ = s.terminer(); assert ev == [] and r['resume']['verdict'] == 'analyse_impossible' and etats[-1][1] == []
    assert Seance(Suivi(), DetecteurDemo()).terminer()[0]['duree_s'] == 0

# --- identifiants recollés ---
def test_identifiant_change_pendant_la_chute():
    sk = scene(CHUTE); sk[79:84] = np.nan; coupe = lambda k, i: 1 if k < 80 else 7; s = SuiviRecolle(Suivi(sk, ids=coupe)); vus = set()
    for _ in range(len(sk)): vus |= set(s.step(IMAGE))
    assert vus == {1}; _, _, ev = jouer(sk, ids=coupe); assert len(ev) == 1

def test_deux_personnes_ne_sont_jamais_recollees():
    a, b = scene(DEBOUT + [(16, 0, 0)]), scene(DEBOUT + [(16, 0, 0)]); b[..., 0] += 60; b[:50] = np.nan      # b arrive à côté de a, toujours présent
    s = SuiviRecolle(Suivi(a, b)); assert [set(s.step(IMAGE)) for _ in range(60)][-1] == {1, 2}
    a[30:] = np.nan; s = SuiviRecolle(Suivi(a, b)); assert [set(s.step(IMAGE)) for _ in range(60)][-1] == {2}      # a parti depuis plus d'une seconde

# --- API ---
def poste(*sks, **k): h = Horloge(); d = tempfile.mkdtemp(); return TestClient(create_app(d, horloge=h, boucle=False, tracker=Suivi(*sks), detecteur=DetecteurDemo(), **k)), h, pathlib.Path(d)
def filmer(c, id_, n): return [c.post(f'/v1/direct/{id_}/image?t={i / FPS}', content=jpeg()).json() for i in range(n)]

def test_seance_complete():
    c, h, d = poste(scene(CHUTE)); c.put('/v1/zones', params={'chambre': '4'}, json=corps(LIT, SOL)); r = c.post('/v1/direct', json={'chambre': '4'}); assert r.status_code == 201; id_ = r.json()['analysis_id']
    o = filmer(c, id_, 200); assert o[-1]['personnes'][0]['etat'] == 'alerte' and len(o[-1]['personnes'][0]['points']) == 17 and set(o[-1]['personnes'][0]['scores']) == set(r.json()['classes'])
    e, = c.get('/v1/events').json(); assert e['alerte'] == 'en_attente' and e['chambre'] == '4' and e['surface']['apres'] == 'sol'      # l'alerte part pendant la séance
    assert c.get(f'/v1/analyses/{id_}').json()['etat'] == 'en_cours' and c.post(f'/v1/direct/{id_}/fin').json()['verdict'] == 'chute'
    assert len(c.get('/v1/events').json()) == 1 and len(c.get(f'/v1/analyses/{id_}/squelette').json()['points']) == 200 and len(c.get(f'/v1/analyses/{id_}/timeline').json()['courbe']) > 10
    assert c.post(f'/v1/direct/{id_}/image?t=99', content=jpeg()).status_code == 410 and c.post(f'/v1/direct/{id_}/fin').status_code == 200 and not list((d / 'tmp').iterdir())

def test_une_seule_seance_et_onglet_ferme():
    c, h, _ = poste(scene(CHUTE)); a = c.post('/v1/direct').json()['analysis_id']; filmer(c, a, 10); assert c.post('/v1/direct').status_code == 409
    h.t += SILENCE_S + 1; b = c.post('/v1/direct'); assert b.status_code == 201 and c.get(f'/v1/analyses/{a}').json()['etat'] == 'termine'

def test_requetes_refusees():
    c, _, _ = poste(scene(CHUTE)); id_ = c.post('/v1/direct').json()['analysis_id']; u = f'/v1/direct/{id_}/image'
    assert c.post(u + '?t=0', content=b'pas une image').status_code == 415 and c.post(u + '?t=0', content=jpeg(3000, 3000)).status_code == 415
    assert c.post(u + '?t=0', content=b'x' * (2 * 1024 * 1024 + 1)).status_code == 413 and c.post(u + '?t=nan', content=jpeg()).status_code == 422
    assert c.post(u + '?t=0', content=jpeg()).status_code == 200 and c.post(u + '?t=0', content=jpeg()).status_code == 409 and c.post('/v1/direct/inconnue/fin').status_code == 404
    k, _, _ = poste(cle='x' * 16); assert k.post('/v1/direct').status_code == 401 and k.post('/v1/apercu').status_code == 401

def test_apercu_mp4():
    import imageio.v3 as iio
    c, _, d = poste(); f = pathlib.Path(tempfile.mkdtemp()) / 'v.avi'; iio.imwrite(f, np.zeros((25, 121, 161, 3), np.uint8)[:, :120, :160], fps=25, codec='mpeg4')
    r = c.post('/v1/apercu', files={'fichier': ('v.avi', f.read_bytes())}); assert r.status_code == 200 and r.content[4:8] == b'ftyp' and not list((d / 'tmp').iterdir())
    assert c.post('/v1/apercu', files={'fichier': ('v.avi', b'rien')}).status_code == 422 and c.post('/v1/analyses', files={'fichier': ('v.mp4', b'')}).status_code == 422 and c.post('/v1/apercu', files={'fichier': ('v.txt', b'x')}).status_code == 415 and not list((d / 'tmp').iterdir())

# --- modèle remplacé à chaud ---
class Faux:
    def __init__(self, v, colonnes=6): self.version, self.sha256, self.c = v, v, colonnes
    def predict_proba(self, X): return np.full((len(X), self.c), 1 / self.c)
def charger(f):
    if not f.exists(): return DetecteurDemo()
    t = f.read_text(); assert t != 'abîmé', 'fichier abîmé'; return Faux(t, 5 if t == 'cinq' else 6)

def test_modele_remplace_sans_redemarrer():
    f = pathlib.Path(tempfile.mkdtemp()) / 'model.onnx'; m = ModeleVivant(f, charger); assert m.actuel().version == 'demo'
    f.write_text('v1'); assert m.actuel().version == 'v1' and m.erreur is None
    for mauvais in ('abîmé', 'cinq'): f.write_text(mauvais); assert m.actuel().version == 'v1' and m.erreur      # l'ancien reste
    f.write_text('v2!'); f.with_suffix('.json').write_text('{"nom": "GRU V2", "seuil": 0.4}'); assert m.actuel().version == 'v2!' and m.fiche == {'nom': 'GRU V2', 'seuil': .4} and m.erreur is None
    f.with_suffix('.json').write_text('{"seuil": 7}'); assert m.actuel().version == 'v2!' and 'seuil' in m.erreur and m.fiche['seuil'] == .4

def test_api_annonce_le_modele_et_son_seuil():
    f = pathlib.Path(tempfile.mkdtemp()) / 'model.onnx'; c = TestClient(create_app(tempfile.mkdtemp(), boucle=False, modele=f)); assert c.get('/health').json()['demo']
    f.write_bytes(b'pas un modele'); r = c.get('/health').json(); assert r['demo'] and r['modele_erreur']
    vrai = ROOT / 'models' / 'model.onnx'
    if vrai.exists():
        shutil.copy(vrai, f); f.with_suffix('.json').write_text('{"nom": "V2", "seuil": 0.7}'); r = c.get('/health').json(); assert not r['demo'] and r['modele_erreur'] is None and r['modele_nom'] == 'V2'
        assert c.get('/v1/settings').json()['seuil'] == .7

def test_installer_un_modele():
    from installer_modele import installer
    vrai = ROOT / 'models' / 'model.onnx'; d = pathlib.Path(tempfile.mkdtemp())
    if not vrai.exists(): return
    installer(vrai, d, 'V1', .6); assert (d / 'model.onnx').exists() and json.loads((d / 'model.json').read_text('utf-8'))['seuil'] == .6
    (d / 'mauvais.onnx').write_bytes(b'x')
    try: installer(d / 'mauvais.onnx', d); raise AssertionError('accepté')
    except ValueError: assert charger_detecteur(d / 'model.onnx').version != 'demo' and (d / 'model.json').exists()
    installer(vrai, d); assert not (d / 'model.json').exists() and (d / 'precedent' / 'model.json').exists()      # le seuil de l'ancien ne passe pas au nouveau

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('OK', n)
