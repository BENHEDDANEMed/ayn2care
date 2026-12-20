"""Pourquoi 3 s ? GRU + vitesse réentraîné avec des fenêtres de 3 ; 2 ; 2,5 ; 1,5 s : une scène laissée de côté, 3 graines, un seul changement.
Usage : python scripts/duree_fenetre.py [--durees 3,2,2.5,1.5] [--sortie dossier]      (long sur processeur ; reprend où il s'est arrêté)

Hypothèse écrite avant de lancer : une fenêtre plus courte retrouve les clips courts et les chutes brèves.
Règle : une durée remplace 3 s seulement si, une fois les clips courts complétés des deux côtés (`completer`), l'intervalle à 95 % de son gain
de rappel ne contient pas 0 et si les vidéos sans chute touchées n'augmentent pas de façon établie.
Attention : ce tableau compare sur les données notées. C'est une étude d'influence, pas un score à publier."""
import argparse, csv, pathlib, sys
import numpy as np, torch
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); sys.path.insert(0, str(R / 'scripts'))
import etude_reglages as E
import src.evaluation.evaluate as EV
import src.pipeline as PI
import src.preprocess.windows as W
from src.decision.decider import decider
D = R / 'data' / 'processed'


def duree(s): W.WIN_S = EV.WIN_S = PI.WIN_S = s


def preparer(s, S, chutes_img, classe):
    """Fenêtres de s secondes, mêmes étiquettes qu'A4b. Clips courts complétés, marqués à part (jamais utilisés à l'entraînement)."""
    duree(s); X, y, g, t, court = [], [], [], [], []; sk_ = {}
    for v, (sk, idx, fps, size) in S.items():
        fs = EV.FPS_SOURCE[EV.source(v)]; complet, k = PI.completer(sk, fps); sk_[v] = (complet, fps, size, k / fps)
        for a, x, c in W.make_windows(complet, fps):
            cf = int(idx[min(c, len(idx) - 1)]) if not k else (c - k) / fps * fs; l = classe.get(v, 5)
            if v in chutes_img: d, f = chutes_img[v]; h = s * fs / 2; l = 0 if max(0, min(cf + h, f) - max(cf - h, d)) >= .5 * max(1, f - d) else 1 if cf > f else 5
            X.append(x); y.append(l); g.append(v); t.append(cf / fs); court.append(k > 0)
    return np.stack(X), np.array(y), np.array(g), np.array(t), np.array(court), sk_


def main():
    a = argparse.ArgumentParser(); a.add_argument('--durees', default='3,2,2.5,1.5'); a.add_argument('--sortie', default=str(D / 'duree_fenetre')); a = a.parse_args()
    out = pathlib.Path(a.sortie); out.mkdir(exist_ok=True); _, y0, g0, t0 = EV.charger(D / 'oof_seeds_nano_vit.npz', 'GRU'); ch = EV.lire_chutes(D / 'events.csv'); S = {}; B = {}
    with open(D / 'events.csv', encoding='utf-8') as f: img = {r['video_id']: (float(r['start']), float(r['end'])) for r in csv.DictReader(f)}
    for f in sorted((D / 'skeletons').glob('*.npz')):
        if EV.chute_non_datee(f.stem, ch): continue
        with np.load(f) as z: S[f.stem] = (z['sk'], z['idx'], float(z['fps']), tuple(z['size']))
    S = {v: S[v] for v in [*dict.fromkeys(g0), *(v for v in S if v not in set(g0))]}      # ordre d'A4b : il change les tirages
    classe = {v: int(y0[g0 == v][0]) for v in set(g0) if v not in ch}
    for s in [float(x) for x in a.durees.split(',')]:
        X, y, g, t, court, sk_ = preparer(s, S, img, classe); sc = np.array([EV.scene(v) for v in g])
        if s == 3: m = ~court; assert (y[m] == y0).all() and (g[m] == g0).all() and np.allclose(t[m], t0), 'les fenêtres de 3 s doivent être celles d\'A4b'
        P = np.zeros((3, len(y), 6)); Xt = torch.as_tensor(X, device=E.DEV)
        for graine in range(3):
            for r in sorted(set(sc)):
                f = out / f'{s}_{r}_g{graine}.npy'; te = np.where(sc == r)[0]
                if not f.exists(): tr, va = E.decoupe(np.where((sc != r) & ~court)[0], y, g); np.save(f, E.predire(E.entrainer(E.BASE, graine, tr, va, Xt, y)[0], Xt[te])); print(s, r, graine, flush=True)
                P[graine, te] = np.load(f)
        dec = []
        for p in P:
            d = {}
            for v, (sk, fps, size, av) in sk_.items():
                i = np.where(g == v)[0]; d[v] = [dict(e, **{k: e[k] - av for k in ('debut_s', 'fin_s', 't_alerte_s')}) for e in decider(p[i], t[i] + av, t[i] + av + s / 2, sk, fps, size)] if len(i) else []
            dec.append(d)
        m = ~court; B[s] = {'sans compléter': EV.par_video(P[:, m], y[m], g[m], t[m], ch, .5), 'complété': EV.par_video(P, y, g, t, ch, .5), 'complété + second regard': EV.par_video(P, y, g, t, ch, .5, dec)}; pc = lambda q: '[{:.1f} ; {:.1f}]'.format(*(100 * z for z in q))
        print(f"\nFenêtre de {s} s\n| Variante | Rappel [95 %] | Vidéos sans chute touchées [95 %] | F1 |\n|---|---|---|---|")
        for n, b in B[s].items():
            u, fa = b['detectee'].sum(1), b['fausses'].sum(1); print(f"| {n} | {100 * b['detectee'].mean():.1f} % {pc(EV.intervalle(b['detectee']))} | {b['touchee'].sum(1).mean():.1f}/{len(b['sans_chute'])} {pc(EV.intervalle(b['touchee']))} | {np.mean(2 * u / (len(ch) + u + fa)):.2f} |")
            if s != 3 and 3. in B:
                o = B[3.][n]; vs = [v for v in b['sans_chute'] if v in o['sans_chute']]; e = lambda q, k, l: q[k].mean(0)[[q[l].index(v) for v in (vs if l == 'sans_chute' else q[l])]]
                for k, l in (('detectee', 'chutes'), ('touchee', 'sans_chute')): d = e(b, k, l) - e(o, k, l); print(f'|   différence avec 3 s, {k} | {100 * d.mean():+.1f} points {pc(EV.intervalle(d[None]))} | | |')
        sys.stdout.flush()


if __name__ == '__main__': main()
