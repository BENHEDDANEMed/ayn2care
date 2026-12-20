"""API B5 sur des squelettes synthétiques, horloge simulée. Lancer : python tests/test_api.py"""
import asyncio, io, sys, json, pathlib, sqlite3, tempfile, time, numpy as np
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
from fastapi.testclient import TestClient
from api.main import create_app, seuil_pour_budget
from src.pipeline import DetecteurDemo
from test_decider import scene, CHUTE, DEBOUT

class Horloge:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t

class ToujoursAlarme:
    """Le premier regard sonne partout : le second regard doit annuler quand la personne reste debout."""
    version, sha256 = 'test', None
    def predict_proba(self, X):
        P = np.full((len(X), 6), .02); P[:, 0] = .9; return P

def client(**k):
    k.setdefault('detecteur', DetecteurDemo())          # résultats identiques que model.onnx soit présent ou non
    h = Horloge(); app = create_app(tempfile.mkdtemp(), horloge=h, boucle=False, **k); return TestClient(app), app, h

def npz(sk, fps=15.0, size=(320, 240)):
    b = io.BytesIO(); np.savez(b, sk=sk, fps=fps, size=size); return ('s.npz', b.getvalue())

def envoyer(c, fichier):
    r = c.post('/v1/analyses', files={'fichier': fichier}); assert r.status_code == 202, r.text
    return r.json()['analysis_id']

def test_sante_et_modele_demo():
    c, _, _ = client()
    assert c.get('/health').json()['etat'] == 'ok'
    m = c.get('/v1/model').json(); assert m['demo'] and m['version'] == 'demo' and m['classes'][0] == 'chute'

def test_chute_donne_une_alerte():
    c, _, _ = client(); a = envoyer(c, npz(scene(CHUTE)))
    r = c.get(f'/v1/analyses/{a}').json()
    assert r['etat'] == 'termine' and r['verdict'] == 'chute' and abs(r['debut_s'] - 5) <= 1 and r['modele']['version'] == 'demo'
    t = c.get(f'/v1/analyses/{a}/timeline').json()
    assert len(t['courbe']) > 10 and set(t['courbe'][0]['probas']) == set(t['classes'])
    e, = t['evenements']; assert e['statut'] == 'confirme' and e['alerte'] == 'en_attente'

def test_assis_sans_alerte():
    c, _, _ = client(); a = envoyer(c, npz(scene(DEBOUT + [(6, .7, 10), (16, .7, 10)])))
    assert c.get(f'/v1/analyses/{a}').json()['verdict'] == 'pas_de_chute'
    assert c.get('/v1/events', params={'alerte': 'en_attente'}).json() == []

def test_analyse_impossible_visible_partout():
    c, _, _ = client(); a = envoyer(c, npz(scene(CHUTE)[:8])); b = envoyer(c, npz(scene(CHUTE)))
    assert c.get(f'/v1/analyses/{a}').json()['verdict'] == 'analyse_impossible'
    assert {x['id']: x['verdict'] for x in c.get('/v1/analyses').json()} == {a: 'analyse_impossible', b: 'chute'}

def test_alarme_annulee_ne_peut_pas_etre_acquittee():
    c, _, _ = client(detecteur=ToujoursAlarme()); a = envoyer(c, npz(scene(DEBOUT + [(16, 0, 0)])))
    r = c.get(f'/v1/analyses/{a}').json(); assert r['verdict'] == 'pas_de_chute' and 'annulée' in r['explication'][0]
    e = c.get('/v1/events', params={'statut': 'annule'}).json()[0]
    assert e['alerte'] is None and c.post(f"/v1/events/{e['id']}/ack").status_code == 409

def test_accuse_puis_escalade_horloge_simulee():
    c, app, h = client(); envoyer(c, npz(scene(CHUTE))); envoyer(c, npz(scene(CHUTE)))
    e1, e2 = c.get('/v1/events', params={'statut': 'confirme'}).json()
    h.t += 30; r = c.post(f"/v1/events/{e1['id']}/ack", json={'par': 'Inès'}).json(); assert r['alerte'] == 'acquittee'
    h.t += 5; c.post(f"/v1/events/{e1['id']}/ack", json={'par': 'autre'})        # second clic : on garde le premier
    assert c.get('/v1/events').json()[0]['ack_par'] == 'Inès'
    h.t += 20; assert app.state.verifier_escalades() == []                    # 55 s : pas encore
    h.t += 6; assert app.state.verifier_escalades() == [e2['id']]             # 61 s sans accusé : escaladée, une fois
    assert app.state.verifier_escalades() == []
    assert [e['alerte'] for e in c.get('/v1/events').json()] == ['acquittee', 'escaladee']

def test_websocket_annonce_alertes():
    c, app, h = client()
    with c.websocket_connect('/v1/ws/alerts') as ws:
        assert ws.receive_json() == {'type': 'bonjour', 'alertes_ouvertes': []}
        envoyer(c, npz(scene(CHUTE))); m = ws.receive_json()
        assert m['type'] == 'alerte' and m['evenement']['alerte'] == 'en_attente'
        h.t += 61; app.state.verifier_escalades(); assert ws.receive_json()['type'] == 'escalade'
    with c.websocket_connect('/v1/ws/alerts') as ws:                            # nouveau client : voit l'alerte ouverte
        assert len(ws.receive_json()['alertes_ouvertes']) == 1

def test_qualification_et_atlas():
    c, _, _ = client(); envoyer(c, npz(scene(CHUTE)))
    i = c.get('/v1/events').json()[0]['id']
    assert c.post(f'/v1/events/{i}/feedback', json={'verdict': 'peut-etre'}).status_code == 422
    c.post(f'/v1/events/{i}/feedback', json={'verdict': 'fausse_alarme', 'commentaire': 'assise par terre'})
    fp, = c.get('/v1/events', params={'verdict': 'fausse_alarme'}).json(); assert fp['commentaire'] == 'assise par terre'

def test_fichiers_refuses_ou_invalides():
    c, _, _ = client()
    assert c.post('/v1/analyses', files={'fichier': ('a.exe', b'x')}).status_code == 415
    a = envoyer(c, npz(np.zeros((50, 17, 2), np.float32)))
    r = c.get(f'/v1/analyses/{a}').json(); assert r['etat'] == 'erreur' and '(N, 17, 3)' in r['erreur']
    assert c.get(f'/v1/analyses/{a}/timeline').status_code == 409 and c.get('/v1/analyses/inconnue').status_code == 404

def test_video_effacee_meme_en_cas_echec():
    """EF5 : la vidéo envoyée ne reste jamais sur le disque (ici la pose échoue : fichier vidéo invalide)."""
    c, app, _ = client(); a = envoyer(c, ('v.mp4', b'pas une video'))
    assert c.get(f'/v1/analyses/{a}').json()['etat'] == 'erreur'
    dossier = pathlib.Path(app.state.store.chemin).parent
    assert not any((dossier / 'tmp').iterdir()) and not any((dossier / 'squelettes').iterdir())

def test_redemarrage_apres_arret_brutal():
    d = tempfile.mkdtemp(); app = create_app(d, detecteur=DetecteurDemo(), boucle=False)
    (pathlib.Path(d) / 'tmp' / 'x.avi').write_bytes(b'video')
    from api.store import Store
    Store(pathlib.Path(d) / 'ayn2care.db').nouvelle_analyse('a1', 'avi', 0)
    create_app(d, detecteur=DetecteurDemo(), boucle=False)      # simple import : rien n'est effacé
    assert any((pathlib.Path(d) / 'tmp').iterdir())
    with TestClient(app) as c:                                  # démarrage du serveur : nettoyage
        assert not any((pathlib.Path(d) / 'tmp').iterdir())
        r = c.get('/v1/analyses/a1').json(); assert r['etat'] == 'erreur' and 'redémarrage' in r['erreur']

def test_budget_vers_seuil():
    table = [dict(seuil=.5, fa_par_heure=2.0, rappel=.95), dict(seuil=.8, fa_par_heure=.1, rappel=.9), dict(seuil=.95, fa_par_heure=.03, rappel=.7)]
    assert seuil_pour_budget(3, table) == (table[1], True) and seuil_pour_budget(.1, table) == (table[2], False)
    c, _, _ = client(table_budget=pathlib.Path(tempfile.mkdtemp()) / 'absente.json')
    r = c.put('/v1/settings/alarm-budget', json={'fausses_alarmes_par_jour': 1}).json()
    assert r['seuil'] == .5 and 'absente' in r['source_seuil'] and r['fausses_alarmes_par_jour'] == 1
    f = pathlib.Path(tempfile.mkdtemp()) / 'budget_seuils.json'; f.write_text(json.dumps(table), 'utf-8')
    c, _, _ = client(table_budget=f)
    assert c.put('/v1/settings/alarm-budget', json={'fausses_alarmes_par_jour': 3}).json()['seuil'] == .8
    assert c.put('/v1/settings/alarm-budget', json={'fausses_alarmes_par_jour': 0}).status_code == 422

def test_erreur_sans_chemin_et_tmp_vide():
    c, app, _ = client(); tmp = pathlib.Path(app.state.store.chemin).parent / 'tmp'
    for f in (('v.mp4', b'pas une video'), ('s.npz', b'pas un npz'), npz(np.zeros((5, 3), np.float32))):
        r = c.get(f'/v1/analyses/{envoyer(c, f)}').json()
        assert r['etat'] == 'erreur' and 'tmp' not in r['erreur'] and 'pickle' not in r['erreur'] and len(r['erreur']) < 200, r['erreur']
        assert not any(tmp.iterdir()), f[0]

def test_json_non_fini_ou_texte_invalide_donne_422():
    c, _, _ = client(); c = TestClient(c.app, raise_server_exceptions=False); j = {'Content-Type': 'application/json'}
    for v in ('NaN', 'Infinity', '1e999'):
        assert c.put('/v1/settings/alarm-budget', content='{"fausses_alarmes_par_jour":%s}' % v, headers=j).status_code == 422, v
    r = c.post('/v1/events/1/ack', content='{"par":"\\ud800"}', headers=j)
    assert r.status_code == 422 and set(r.json()['detail'][0]) == {'type', 'loc', 'msg'}

def test_identifiant_trop_grand_donne_404():
    c, _, _ = client(); c = TestClient(c.app, raise_server_exceptions=False); i = 10 ** 23
    assert c.post(f'/v1/events/{i}/ack').status_code == 404
    assert c.post(f'/v1/events/{i}/feedback', json={'verdict': 'autre'}).status_code == 404

def test_second_verdict_garde_le_commentaire():
    c, _, _ = client(); envoyer(c, npz(scene(CHUTE))); u = f"/v1/events/{c.get('/v1/events').json()[0]['id']}/feedback"
    c.post(u, json={'verdict': 'autre', 'commentaire': 'note'})
    r = c.post(u, json={'verdict': 'fausse_alarme'}).json(); assert r['verdict_soignant'] == 'fausse_alarme' and r['commentaire'] == 'note'

def test_websocket_s_arrete_a_la_deconnexion():
    _, app, _ = client(); messages = [{'type': 'websocket.connect'}, {'type': 'websocket.disconnect', 'code': 1000}]
    async def recevoir():
        if messages: return messages.pop(0)
        await asyncio.Event().wait()
    async def envoi(m): pass
    portee = dict(type='websocket', path='/v1/ws/alerts', raw_path=b'/v1/ws/alerts', root_path='', scheme='ws', query_string=b'',
                  headers=[], client=('127.0.0.1', 5000), server=('127.0.0.1', 8000), subprotocols=[])
    asyncio.run(asyncio.wait_for(app(portee, recevoir, envoi), 3))      # sans le correctif : boucle sans fin, TimeoutError

def test_escalade_survit_a_une_erreur_sqlite():
    app = create_app(tempfile.mkdtemp(), detecteur=DetecteurDemo()); appels = []
    def escalader(*_):
        appels.append(1)
        if len(appels) == 1: raise sqlite3.OperationalError('database is locked')
        return []
    app.state.store.escalader = escalader
    with TestClient(app): time.sleep(1.6)
    assert len(appels) >= 2

def test_origine_etrangere_refusee_sans_cle():
    from starlette.websockets import WebSocketDisconnect
    c, _, _ = client(cle='')
    for o in ('https://evil.example', 'null', 'http://localhost.evil.example', 'http://[x'):
        assert c.post('/v1/events/1/ack', headers={'Origin': o}).status_code == 401, o
        try:
            with c.websocket_connect('/v1/ws/alerts', headers={'Origin': o}) as ws: ws.receive_json()
            raise AssertionError('WebSocket accepté : ' + o)
        except WebSocketDisconnect as ex: assert ex.code == 1008
    for o in ('http://localhost:5173', 'http://127.0.0.1:5173', 'http://[::1]:5173'):
        r = c.get('/v1/events', headers={'Origin': o}); assert r.status_code == 200, o
    assert c.get('/health', headers={'Origin': 'http://localhost:5173'}).headers.get('access-control-allow-origin') == 'http://localhost:5173'

if __name__ == '__main__':
    ko = 0
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            try: f(); print('OK', n)
            except Exception as ex: ko += 1; print('ECHEC', n, type(ex).__name__, ex)
    sys.exit(ko > 0)
