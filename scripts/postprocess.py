"""Post-traitement : lissage (k fenêtres consécutives) + confirmation « au sol » (P(au_sol_apres_chute)).
Usage : python scripts/postprocess.py data/processed/oof.npz [Transformer|GRU]
Choix des paramètres EN IMBRIQUÉ : pour chaque scène de test, ils sont choisis sur les 4 autres.
Alarme comptée juste si elle tombe sur une fenêtre chute/après-chute (ou <= 2 fenêtres = 1 s avant)."""
import re, sys, itertools, numpy as np, pandas as pd
STRIDE = 0.5; TOL = 2; MIN_RECALL = 0.90
GRID = [(t, k, n, t2) for t in (.3, .5, .7, .9) for k in (1, 2, 3, 4) for n, t2 in [(0, None)] + [(n, t2) for n in (4, 8) for t2 in (.1, .2, .3)]]

def video_stats(P, y, group, cf, idx, t, k, n, t2):
    det = nfall = fa = 0; wins = 0
    for g in np.unique(group[idx]):
        w = idx[group[idx] == g]; w = w[np.argsort(cf[w])]; p = P[w]; yy = y[w]; L = len(w); wins += L
        a = p[:, 0] >= t; run = np.array([a[max(0, i - k + 1):i + 1].all() and i >= k - 1 for i in range(L)])
        conf = np.ones(L, bool) if t2 is None else np.array([p[i:i + n + 1, 1].max() >= t2 for i in range(L)])
        ev = run & conf; start = ev & ~np.r_[False, ev[:-1]]
        ok = np.isin(yy, [0, 1]); ok = ok | np.r_[ok[TOL:], [False] * TOL] if TOL else ok   # tolérance avant la chute
        if (yy == 0).any(): nfall += 1; det += int((ev & ok).any())
        fa += int((start & ~ok).sum())
    return nfall, det, fa, wins * STRIDE / 3600

def run(path, arch):
    d = np.load(path, allow_pickle=True); P, y, group, cf = d[arch], d['y'], d['group'], d['cf']
    scene = np.array([re.search(r'le2i_(.+?)_video', g).group(1) if g.startswith('le2i') else 'ur' for g in group])
    S = {s: {c: video_stats(P, y, group, cf, np.where(scene == s)[0], *c) for c in GRID} for s in sorted(set(scene))}
    def agg(scenes, c): v = np.array([S[s][c] for s in scenes]); return v[:, 0].sum(), v[:, 1].sum(), v[:, 2].sum(), v[:, 3].sum()
    base = (.5, 1, 0, None); sc = list(S)
    nf, dt, fa, h = agg(sc, base); print(f'{arch} | AVANT (seuil .5, sans lissage) : rappel {dt}/{nf} ({dt/nf:.0%}), {fa/h:.0f} fausses alarmes/h')
    rows = []
    for s in sc:                                   # sélection sur les autres scènes, évaluation sur s
        rest = [r for r in sc if r != s]; ok = [c for c in GRID if agg(rest, c)[1] / agg(rest, c)[0] >= MIN_RECALL]
        c = min(ok, key=lambda c: agg(rest, c)[2] / agg(rest, c)[3]) if ok else base; v = S[s][c]
        rows.append(dict(pli=s, params=c, nfall=v[0], det=v[1], fa=v[2], h=v[3]))
    r = pd.DataFrame(rows); print(r.assign(fa_h=(r.fa / r.h).round(1)).drop(columns=['h']).to_string(index=False))
    nf, dt, fa, h = r.nfall.sum(), r.det.sum(), r.fa.sum(), r.h.sum()
    print(f'{arch} | APRÈS (paramètres choisis hors scène) : rappel {dt}/{nf} ({dt/nf:.0%}), {fa/h:.0f} fausses alarmes/h')
    print('\nCompromis poolé (indicatif, paramètres vus) — rappel >= 90 % :')
    pool = sorted([(agg(sc, c)[2] / agg(sc, c)[3], agg(sc, c)[1] / agg(sc, c)[0], c) for c in GRID if agg(sc, c)[1] / agg(sc, c)[0] >= .90])[:8]
    for fah, rec, c in pool: print(f'  {fah:6.1f} fa/h | rappel {rec:.0%} | seuil {c[0]}, k={c[1]}, confirm n={c[2]}, t2={c[3]}')

if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'Transformer')
