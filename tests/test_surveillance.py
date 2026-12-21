"""Surveillance simulée des chambres. Lancer : python tests/test_surveillance.py"""
import pathlib, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'ui'))
import numpy as np
import pytest
from fastapi.testclient import TestClient
import src.surveillance as S
from api.main import create_app
from demo.scenarios import fichier_npz
from src.decision.decider import Reglages
from src.pipeline import DetecteurDemo


V = ['le2i_Home_01_video_1_', 'le2i_Home_01_video_2_', 'le2i_Home_02_video_3_', 'le2i_Home_02_video_4_', 'ur_x_cam0_rgb_fall_07_cam0_rgb']


@pytest.fixture
def source(monkeypatch):
    d = pathlib.Path(tempfile.mkdtemp()) / 'skeletons'; d.mkdir(); (d.parent / 'events.csv').write_text('video_id,start\n' + V[1] + ',3\n', 'utf-8')
    for v, cle in zip(V, ('glissade', 'chute', 'glissade', 'pose_perdue', 'chute')): (d / f'{v}.npz').write_bytes(fichier_npz(cle))
    videos = d.parent / 'videos'; videos.mkdir(); (videos / f'{V[4]}.mp4').write_bytes(b'mp4'); monkeypatch.setattr(S, 'VIDEOS', videos)
    monkeypatch.setattr(S.ouvrir, '__defaults__', (S.ouvrir.__defaults__[0], d, videos, 0.)); monkeypatch.setattr(S.catalogue, '__defaults__', (d, videos))
    return d


def test_catalogue_et_choix(source):
    c = S.catalogue(); assert c[0] == dict(id=V[4], nom='UR Fall, chute 7', chute=True, image=True) and len(c) == 5
    assert {v['id'] for v in c if v['chute']} == {V[1], V[4]} and S.par_defaut(c)[0] == V[4] and S.scene(V[0]) == 'Home_01' and S.scene(V[4]) == 'ur'
    with pytest.raises(FileNotFoundError): S.ouvrir(['../secret'], DetecteurDemo(), Reglages())


def test_choix_melange_quand_toutes_les_videos_ont_une_image():
    l = [dict(id=f'le2i_{p}_{k}', chute=c, image=True) for p, c in (('A', True), ('B', True), ('C', False)) for k in range(30)]
    d = S.par_defaut(l); assert len(set(d)) == 12 and sum('_C_' in v for v in d) >= 6 and {v.split('_')[1] for v in d} == {'A', 'B', 'C'}


def test_modele_de_test_seulement_avec_son_modele_final(source, tmp_path):
    import hashlib, json, types
    from src.model.detector import MODEL_PATH
    if not pathlib.Path(MODEL_PATH).exists(): pytest.skip('model.onnx absent')
    f = tmp_path / 'modeles_test.json'; (tmp_path / 'modeles_test').mkdir(); b = pathlib.Path(MODEL_PATH).read_bytes(); (tmp_path / 'modeles_test' / 'ur.onnx').write_bytes(b)
    f.write_text(json.dumps(dict(final_sha256='abc', modeles=dict(ur=dict(sha256=hashlib.sha256(b).hexdigest())))), 'utf-8'); final, autre = (types.SimpleNamespace(sha256=x) for x in ('abc', 'def'))
    assert S.detecteur_de_test(V[4], final, f)[1] and S.detecteur_de_test(V[4], autre, f) == (autre, False) and S.detecteur_de_test(V[0], final, f) == (final, False)


def test_alerte_au_bon_moment_dans_la_bonne_chambre(source):
    cam = S.ouvrir(V[:2], DetecteurDemo(), Reglages())[1]; quand = []; assert cam.chambre == '102'
    for k in range(400):
        quand += [(k / 25, e) for e in cam.avancer(k / 25)]
    t, e = quand[0]
    assert len(quand) == 1 and e['statut'] == 'confirme' and 5 < t < 10 and abs(t - e['t_alerte_s']) < .6 and cam.vue['personnes'][0]['etat'] == 'alerte'
    cam.avancer(60); assert cam.fini


def test_meme_resultat_quand_le_poste_est_lent(source):
    def alertes(pas):
        cam = S.ouvrir(V[1:2], DetecteurDemo(), Reglages())[0]; k, out = 0, []
        while not cam.fini: out += [(e['statut'], e['debut_s'], e['t_alerte_s']) for e in cam.avancer(k * pas)]; k += 1
        return out
    assert alertes(.04) == alertes(.7) != []


def test_descente_sans_suite_effacee_a_la_fin(source):
    cam = S.ouvrir(V[:1], DetecteurDemo(), Reglages())[0]; cam.vue = dict(personnes=[dict(etat='descente', raison=None), dict(etat='alerte', raison='au sol, immobile')])
    cam.conclure([]); assert [p['etat'] for p in cam.vue['personnes']] == ['calme', 'alerte']      # une alerte, elle, ne s'efface jamais


def test_api_suit_puis_enregistre_chaque_chambre(source):
    with TestClient(create_app(pathlib.Path(tempfile.mkdtemp()), detecteur=DetecteurDemo())) as c:
        assert c.get('/v1/surveillance').json() == dict(active=False, chambres=[])
        r = c.post('/v1/surveillance', json=dict(videos=V[:4])); assert r.status_code == 201 and [x['chambre'] for x in r.json()['chambres']] == ['101', '102', '103', '104']
        assert c.get('/v1/videos').json()['defaut'][0] == V[4] and c.get(f'/v1/videos/{V[4]}').content == b'mp4' and c.get(f'/v1/videos/{V[0]}').status_code == 404
        time.sleep(1); v = c.get('/v1/surveillance').json(); assert v['active'] and all(x['t'] > .3 and x['personnes'] for x in v['chambres'])
        assert not c.post('/v1/surveillance/fin').json()['active']
        a = c.get('/v1/analyses').json(); assert len(a) == 4 and all(x['etat'] == 'termine' for x in a) and {x['chambre'] for x in a} == {'101', '102', '103', '104'}


def test_reconnait_la_video_meme_reechantillonnee(source, tmp_path):
    with np.load(source / f'{V[4]}.npz') as z: sk, fps = z['sk'], float(z['fps'])
    lent = sk[(np.arange(int(len(sk) / fps * 10)) / 10 * fps + 1e-3).astype(int)]; videos = tmp_path / 'v'; videos.mkdir(); (videos / f'{V[4]}.mp4').write_bytes(b'mp4')
    seul = tmp_path / 's'; seul.mkdir(); (seul / f'{V[4]}.npz').write_bytes((source / f'{V[4]}.npz').read_bytes())
    ou = lambda s, f, v=videos: S.enregistrement(s, f, seul, v)
    assert ou(sk, fps) == ou(lent, 10.) == V[4] and ou(sk + [12, 0, 0], fps) is None      # autre personne, même geste : jamais montrée
    assert ou(sk, fps, tmp_path) is None and ou(np.full_like(sk, np.nan), fps) is None


def test_mesures_affichees_sont_celles_de_la_decision():
    from src.pipeline import analyser_squelette, mesures
    from tests.test_decider import scene
    sk = scene([(0, 0, 0), (5, 0, 0), (5.8, 1.5, 85), (16, 1.5, 85)]); sk = sk[0] if isinstance(sk, tuple) else sk
    m = mesures(sk, 15.); e = analyser_squelette(sk, 15., detecteur=DetecteurDemo())['evenements'][0]; i = round(e['t_alerte_s'] * 15)
    assert len(m['angle']) == len(sk) and e['statut'] == 'confirme' and m['angle'][i] > 30 and m['descente'][i] >= 1 and m['angle'][30] < 5 and m['descente'][30] < .2
    assert len(mesures(sk[:30], 15.)['angle']) == 30      # clip complété : les images ajoutées ne sont pas rendues


def test_enregistrements_absents(source):
    for f in source.iterdir(): f.unlink()
    with TestClient(create_app(pathlib.Path(tempfile.mkdtemp()), detecteur=DetecteurDemo())) as c: assert c.post('/v1/surveillance').status_code == 503


if __name__ == '__main__': raise SystemExit(pytest.main([__file__, '-q']))
