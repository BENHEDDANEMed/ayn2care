"""B8 : clé d'accès de l'API. Lancer : python -m pytest tests/test_securite.py"""
import sys, pathlib, pytest
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_api import client

CLE = 'une-cle-de-test-assez-longue'
ROUTES = ['/v1/analyses', '/v1/events', '/v1/settings', '/v1/model', '/v1/analyses/x/squelette']

def test_sans_la_bonne_cle_tout_est_refuse_sauf_la_sante():
    c, _, _ = client(cle=CLE)
    assert c.get('/health').status_code == 200
    for route in ROUTES:
        assert c.get(route).status_code == 401 and c.get(route, headers={'X-Cle-API': CLE + 'x'}).status_code == 401
    assert c.post('/v1/analyses', files={'fichier': ('s.npz', b'x')}).status_code == 401
    assert c.put('/v1/settings/alarm-budget', json={'fausses_alarmes_par_jour': 1}).status_code == 401
    assert c.post('/v1/events/1/ack').status_code == 401

def test_avec_la_cle_l_acces_est_ouvert():
    c, _, _ = client(cle=CLE)
    assert c.get('/v1/analyses', headers={'X-Cle-API': CLE}).status_code == 200

def test_websocket_protege():
    c, _, _ = client(cle=CLE)
    with pytest.raises(WebSocketDisconnect) as refus:
        with c.websocket_connect('/v1/ws/alerts') as ws: ws.receive_json()
    assert refus.value.code == 1008
    with c.websocket_connect('/v1/ws/alerts', headers={'X-Cle-API': CLE}) as ws: assert ws.receive_json()['type'] == 'bonjour'

def test_sans_cle_configuree_seule_la_machine_locale_entre():
    _, app, _ = client(cle='')
    assert TestClient(app, client=('127.0.0.1', 5000)).get('/v1/analyses').status_code == 200
    loin = TestClient(app, client=('192.168.1.20', 5000))
    assert loin.get('/v1/analyses').status_code == 401 and loin.get('/health').status_code == 200

def test_cle_trop_courte_refusee():
    with pytest.raises(ValueError): client(cle='1234')

def test_la_cle_vient_de_l_environnement(monkeypatch):
    monkeypatch.setenv('AYN2_CLE', CLE)
    c, _, _ = client()
    assert c.get('/v1/analyses').status_code == 401
