"""Clips de moins de 3 s : que donne `completer` (src/pipeline.py) ? Modèles réentraînés SANS UR Fall, 3 graines.
Usage : python scripts/clips_courts.py [--modeles dossier]      (environ 10 min sur processeur)

Hypothèse écrite avant de lancer : répéter la première pose visible au début retrouve au moins 5 des 6 chutes datées sans fenêtre.
Règle de succès : au moins 5/6 sur chacune des 3 graines, et pas plus d'une nouvelle fausse alarme sur les 2 clips courts sans chute.
Contrôle : les vidéos d'UR Fall de plus de 3 s, coupées à 2,3 s puis complétées, ne doivent pas déclencher plus que les vidéos entières."""
import argparse, pathlib, re, sys
import numpy as np, torch
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); sys.path.insert(0, str(R / 'scripts'))
import etude_reglages as E
from src.evaluation.evaluate import CLASSES, charger, lire_chutes, scene
from src.pipeline import analyser_squelette, completer
from src.preprocess.windows import clean, make_windows

D = R / 'data' / 'processed'


class Torch:
    """Modèle PyTorch avec la même interface que FallDetector."""
    version, sha256 = 'sans UR Fall', None
    def __init__(self, m): self.m = m
    def predict_proba(self, X): return E.predire(self.m, torch.as_tensor(np.asarray(X, np.float32), device=E.DEV))


def alarme(sk, fps, size, det):
    """-> (modèle seul au seuil 0,5, modèle + second regard)"""
    r = analyser_squelette(sk, fps, size, det)
    return max((c['probas']['chute'] for c in r['courbe']), default=0) >= .5, r['resume']['verdict'] == 'chute'


def main():
    a = argparse.ArgumentParser(); a.add_argument('--modeles', default=str(D / 'modeles_sans_ur')); a = a.parse_args(); dossier = pathlib.Path(a.modeles); dossier.mkdir(exist_ok=True)
    _, y, group, _ = charger(D / 'oof_seeds_nano_vit.npz', 'GRU'); chutes = lire_chutes(D / 'events.csv'); sc = np.array([scene(v) for v in group]); S = {}
    for f in sorted((D / 'skeletons').glob('*.npz')):
        with np.load(f) as z: S[f.stem] = (z['sk'], float(z['fps']), tuple(z['size']))
    X = np.zeros((len(y), 32, 17, 3), np.float32)
    for v in dict.fromkeys(group):
        W = [w[1] for w in make_windows(*S[v][:2])]; i = np.where(group == v)[0]; assert len(W) == len(i), v; X[i] = W
    X = torch.as_tensor(X, device=E.DEV); tr, va = E.decoupe(np.where(sc != 'ur')[0], y, group); dets = []
    for g in range(3):
        f = dossier / f'gru_g{g}.pt'; m = E.Reseau(E.BASE, 6).to(E.DEV)
        if f.exists(): m.load_state_dict(torch.load(f, map_location=E.DEV, weights_only=True))
        else: m, ep, _ = E.entrainer(E.BASE, g, tr, va, X, y); torch.save(m.state_dict(), f); print(f'graine {g} : époque {ep}', flush=True)
        dets.append(Torch(m.eval()))
    ur = {v: s for v, s in S.items() if scene(v) == 'ur'}; mot = lambda q: ' / '.join(map(str, np.array(q, int).sum(0)))
    court = {v: s for v, s in ur.items() if len(s[0]) < round(3 * s[1])}; type_ = lambda v: 'chute datée' if v in chutes else 'chute non datée' if re.search(r'_fall_\d+', v) else 'sans chute'
    print(f'\n{len(court)} clips de moins de 3 s\n| Type | Clips | Modèle seul (3 graines) | Avec le second regard |\n|---|---|---|---|')
    det = {v: [alarme(*s, d) for d in dets] for v, s in court.items()}
    for t in ('chute datée', 'chute non datée', 'sans chute'):
        q = np.array([det[v] for v in court if type_(v) == t]); print(f'| {t} | {len(q)} | {mot(q[..., 0])} | {mot(q[..., 1])} |')
    for v, r in det.items(): print('  ', v[-26:-9], type_(v), ['alerte' if b else '-' for _, b in r])
    print('\nContrôle : vidéos de plus de 3 s coupées à 2,3 s (fin = 0,5 s après la descente la plus rapide), puis complétées\n| Type | Vidéos | Coupées, modèle seul | Entières, modèle seul |\n|---|---|---|---|')
    for t in ('chute datée', 'sans chute'):
        q = []
        for v, (sk, fps, size) in ur.items():
            if v in court or type_(v) != t: continue
            h = np.nanmean(clean(sk, fps)[0][:, 11:13, 1], 1); k = int(round(.4 * fps)); d = h[k:] - h[:-k]
            if not np.isfinite(d).any(): continue
            b = min(len(sk), int(np.nanargmax(d)) + k + int(.5 * fps)); c = sk[max(0, b - int(round(2.3 * fps))):b]
            q.append([(alarme(c, fps, size, m)[0], alarme(sk, fps, size, m)[0]) for m in dets])
        q = np.array(q); print(f'| {t} | {len(q)} | {mot(q[..., 0])} | {mot(q[..., 1])} |')


if __name__ == '__main__': main()
