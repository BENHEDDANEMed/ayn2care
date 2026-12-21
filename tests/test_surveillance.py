"""Surveillance simulée des chambres. Lancer : python tests/test_surveillance.py"""
import pathlib, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'ui'))
import pytest
from fastapi.testclient import TestClient
import src.surveillance as S
from api.main import create_app
from demo.scenarios import fichier_npz
from src.decision.decider import Reglages
from src.pipeline import DetecteurDemo


@pytest.fixture
def source(monkeypatch):
    d = pathlib.Path(tempfile.mkdtemp())
    for f, cle in zip(S.CHAMBRES.values(), ('glissade', 'chute', 'glissade', 'pose_perdue')): (d / f'{f}.npz').write_bytes(fichier_npz(cle))
    monkeypatch.setattr(S.ouvrir, '__defaults__', (S.ouvrir.__defaults__[0], d))
    return d


def test_alerte_au_bon_moment_dans_la_bonne_chambre(source):
    cam = {c.chambre: c for c in S.ouvrir(DetecteurDemo(), Reglages())}['102']; quand = []
    for k in range(400):
        quand += [(k / 25, e) for e in cam.avancer(k / 25)]
    t, e = quand[0]
    assert len(quand) == 1 and e['statut'] == 'confirme' and 5 < t < 10 and abs(t - e['t_alerte_s']) < .6 and cam.vue['personnes'][0]['etat'] == 'alerte'
    cam.avancer(60); assert cam.fini


def test_meme_resultat_quand_le_poste_est_lent(source):
    def alertes(pas):
        cam = {c.chambre: c for c in S.ouvrir(DetecteurDemo(), Reglages())}['102']; k, out = 0, []
        while not cam.fini: out += [(e['statut'], e['debut_s'], e['t_alerte_s']) for e in cam.avancer(k * pas)]; k += 1
        return out
    assert alertes(.04) == alertes(.7) != []


def test_api_suit_puis_enregistre_chaque_chambre(source):
    with TestClient(create_app(pathlib.Path(tempfile.mkdtemp()), detecteur=DetecteurDemo())) as c:
        assert c.get('/v1/surveillance').json() == dict(active=False, chambres=[])
        r = c.post('/v1/surveillance'); assert r.status_code == 201 and [x['chambre'] for x in r.json()['chambres']] == list(S.CHAMBRES)
        time.sleep(1); v = c.get('/v1/surveillance').json(); assert v['active'] and all(x['t'] > .3 and x['personnes'] for x in v['chambres'])
        assert not c.post('/v1/surveillance/fin').json()['active']
        a = c.get('/v1/analyses').json(); assert len(a) == 4 and all(x['etat'] == 'termine' for x in a) and {x['chambre'] for x in a} == set(S.CHAMBRES)


def test_enregistrements_absents(source):
    for f in source.iterdir(): f.unlink()
    with TestClient(create_app(pathlib.Path(tempfile.mkdtemp()), detecteur=DetecteurDemo())) as c: assert c.post('/v1/surveillance').status_code == 503


if __name__ == '__main__': raise SystemExit(pytest.main([__file__, '-q']))
