"""Analyses complémentaires : défauts de pose, changements de caméra, calibration, importance, confusion, puissance statistique, entraînement.
Usage : python scripts/analyses_complementaires.py ANALYSE [ANALYSE ...] [--modeles dossier] [--essais dossier] [--sortie dossier]
        ANALYSE = pose, camera, importance (modèles .pt), calibration, confusion, puissance (prédictions en cache), entrainement (essais Kaggle), tout
        python scripts/analyses_complementaires.py figures [--images dossier]     (relit les .json de --sortie ; demande matplotlib)

--modeles : 15 fichiers `3.0_<scène>_g<graine>.pt`, chacun entraîné SANS la scène de son nom. Un fichier absent est réentraîné puis enregistré
(mêmes réglages que scripts/duree_fenetre.py ; long sur processeur, et les chiffres peuvent alors changer un peu).
Chaque analyse écrit <sortie>/<analyse>.json. Hypothèses et règles, écrites avant de lancer : docs/ANALYSES_COMPLEMENTAIRES.md.

Ce sont des études d'influence sur des données déjà notées. Elles ne donnent pas un score à publier et ne suffisent pas à changer l'application.
Intervalles à 95 % : on tire les VIDÉOS au hasard avec remise, sauf pour `entrainement` (paires de scènes retirées)."""
import argparse, csv, glob, json, pathlib, sys, warnings
import numpy as np
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); sys.path.insert(0, str(R / 'scripts'))
D = R / 'data' / 'processed'
NOMS = {'Coffee_room_01': 'Café 1', 'Coffee_room_02': 'Café 2', 'Home_01': 'Maison 1', 'Home_02': 'Maison 2', 'ur': 'UR Fall'}
pc = lambda q: '[{:+.1f} ; {:+.1f}]'.format(*q)


# ---------------------------------------------------------------- données et modèles communs
def cache(arch='GRU'):
    """Prédictions hors-pli du rapport -> P (3, N, 6), y, vidéos, t, chutes datées, scènes."""
    import src.evaluation.evaluate as EV
    P, y, g, t = EV.charger(D / 'oof_seeds_nano_vit.npz', arch); return P, y, g, t, EV.lire_chutes(D / 'events.csv'), np.array([EV.scene(v) for v in g])


class Banc:
    """Squelettes, fenêtres de 3 s (clips courts complétés) et modèles entraînés sans la scène testée."""
    def __init__(s, dossier):
        import torch, duree_fenetre as F
        torch.set_num_threads(3); s.F, s.EV, s.E, s.torch = F, F.EV, F.E, torch; _, y0, g0, _, s.ch, _ = cache()
        with open(D / 'events.csv', encoding='utf-8') as f: s.img = {r['video_id']: (float(r['start']), float(r['end'])) for r in csv.DictReader(f)}
        S = {}
        for f in sorted((D / 'skeletons').glob('*.npz')):
            if s.EV.chute_non_datee(f.stem, s.ch): continue
            with np.load(f) as z: S[f.stem] = (z['sk'], z['idx'], float(z['fps']), tuple(z['size']))
        s.S = {v: S[v] for v in [*dict.fromkeys(g0), *(v for v in S if v not in set(g0))]}; s.classe = {v: int(y0[g0 == v][0]) for v in set(g0) if v not in s.ch}
        s.X, s.y, s.g, s.t, s.court, _ = F.preparer(3., s.S, s.img, s.classe); s.sc = np.array([s.EV.scene(v) for v in s.g]); s.M = {}
        dossier = pathlib.Path(dossier); dossier.mkdir(parents=True, exist_ok=True)
        for r in sorted(set(s.sc)):
            for k in range(3):
                f = dossier / f'3.0_{r}_g{k}.pt'; m = s.E.Reseau(s.E.BASE, 6).to(s.E.DEV)
                if f.exists(): m.load_state_dict(torch.load(f, weights_only=True, map_location=s.E.DEV))
                else:
                    print(f'{f.name} absent : réentraînement', flush=True); tr, va = s.E.decoupe(np.where((s.sc != r) & ~s.court)[0], s.y, s.g)
                    m = s.E.entrainer(s.E.BASE, k, tr, va, torch.as_tensor(s.X, device=s.E.DEV), s.y)[0]; torch.save(m.state_dict(), f)
                s.M[r, k] = m.eval()

    def predire(s, X, sc):
        P = np.zeros((3, len(X), 6)); X = s.torch.as_tensor(X, device=s.E.DEV)
        for r, k in s.M:
            i = np.where(sc == r)[0]
            if len(i): P[k, i] = s.E.predire(s.M[r, k], X[i])
        return P

    def mesurer(s, modifier, second=False):
        """modifier(sk, idx, fps, size) -> (sk, idx, fps, size). -> {variante: par_video}, nombre de fenêtres ; None si aucune fenêtre."""
        from src.preprocess.windows import make_windows
        S = {v: modifier(*q) for v, q in s.S.items()}
        if not any(True for sk, _, fps, _ in S.values() for _ in make_windows(sk, fps)): return None, 0
        X, y, g, t, _, sk_ = s.F.preparer(3., S, s.img, s.classe); P = s.predire(X, np.array([s.EV.scene(v) for v in g])); out = {'modele': s.EV.par_video(P, y, g, t, s.ch, .5)}
        if second:
            dec = []
            for p in P:
                d = {}
                for v, (sk, fps, size, av) in sk_.items():
                    i = np.where(g == v)[0]; d[v] = [dict(e, **{k: e[k] - av for k in ('debut_s', 'fin_s', 't_alerte_s')}) for e in s.F.decider(p[i], t[i] + av, t[i] + av + 1.5, sk, fps, size)] if len(i) else []
                dec.append(d)
            out['second'] = s.EV.par_video(P, y, g, t, s.ch, .5, dec)
        return out, len(y)


def resume(b, o=None):
    """par_video -> rappel et vidéos touchées en %, intervalle ; écart avec le témoin o sur les mêmes vidéos."""
    from src.evaluation.evaluate import intervalle
    r = {}
    for k, l in (('detectee', 'chutes'), ('touchee', 'sans_chute')):
        assert o is None or b[l] == o[l], 'les vidéos comparées doivent être les mêmes'
        r[k] = dict(v=100 * b[k].mean(), ic=[100 * q for q in intervalle(b[k])], n=len(b[l]), videos=float(b[k].sum(1).mean()))
        if o is not None: d = b[k].mean(0) - o[k].mean(0); r[k] |= dict(d=100 * d.mean(), dic=[100 * q for q in intervalle(d[None])])
    return r


def ligne(nom, r):
    c = lambda q: f"{q['v']:.1f} {pc(q['ic'])}" + (f" | {q['d']:+.1f} {pc(q['dic'])}" if 'd' in q else ' | -')
    print(f"| {nom} | {c(r['detectee'])} | {c(r['touchee'])} |", flush=True)


# ---------------------------------------------------------------- 1. défauts de pose
def pose(a):
    """Bruit gaussien (part du tronc), points absents au hasard, bas du corps caché. Un seul tirage par condition (graine 123)."""
    B = Banc(a.modeles); out = {}
    def defaut(genre, p):
        rng = np.random.default_rng(123)
        def f(sk, idx, fps, size):
            sk = sk.copy()
            if genre == 'bruit':
                tr = np.nanmedian(np.linalg.norm(np.nanmean(sk[:, [5, 6], :2], 1) - np.nanmean(sk[:, [11, 12], :2], 1), axis=1))
                if np.isfinite(tr): sk[..., :2] += rng.normal(0, p * tr, sk[..., :2].shape)
            elif genre == 'absents': sk[rng.random(sk.shape[:2]) < p] = np.nan
            elif genre == 'cacher': sk[:, p] = np.nan
            return sk, idx, fps, size
        return f
    C = {'Témoin': (None, 0), 'Bruit 1 %': ('bruit', .01), 'Bruit 3 %': ('bruit', .03), 'Bruit 5 %': ('bruit', .05), 'Absents 10 %': ('absents', .1), 'Absents 30 %': ('absents', .3),
         'Absents 50 %': ('absents', .5), 'Hanches et jambes cachées': ('cacher', slice(11, 17)), 'Genoux et chevilles cachés': ('cacher', slice(13, 17))}
    print('| Condition, variante | Rappel [95 %] | Écart | Vidéos sans chute touchées [95 %] | Écart |\n|---|---|---|---|---|')
    for n, c in C.items():
        b, nf = B.mesurer(defaut(*c), True)
        if b is None: out[n] = None; print(f'| {n} | aucune fenêtre : analyse impossible | | | |', flush=True); continue
        if n == 'Témoin': T = b
        out[n] = dict(fenetres=nf, **{k: resume(b[k], None if n == 'Témoin' else T[k]) for k in b})
        for k in b: ligne(f'{n}, {k} ({nf} fenêtres)', out[n][k])
    return out


# ---------------------------------------------------------------- 2. changements de caméra
def camera(a):
    """Cadence, miroir, échelle, translation, roulis, appliqués aux points du squelette. La pose n'est pas recalculée."""
    B = Banc(a.modeles); out = {}; G, Dr = [1, 3, 5, 7, 9, 11, 13, 15], [2, 4, 6, 8, 10, 12, 14, 16]
    def cadence(k): return lambda sk, i, f, sz: (sk[::k], i[::k], f / k, sz)
    def miroir(permuter):
        def f(sk, i, fps, sz):
            s = sk.copy(); s[..., 0] = sz[0] - s[..., 0]
            if permuter: s[:, G + Dr] = s[:, Dr + G]
            return s, i, fps, sz
        return f
    def affine(M, b=(0, 0)):                                    # autour du centre de l'image
        def f(sk, i, fps, sz): s = sk.copy(); c = np.array(sz, float) / 2; s[..., :2] = (s[..., :2] - c) @ np.array(M, float).T + c + b; return s, i, fps, sz
        return f
    rot = lambda deg: affine([[np.cos(np.deg2rad(deg)), -np.sin(np.deg2rad(deg))], [np.sin(np.deg2rad(deg)), np.cos(np.deg2rad(deg))]])
    C = {'Référence': [lambda *q: q], 'Cadence / 2': [cadence(2)], 'Cadence / 3': [cadence(3)], 'Miroir': [miroir(True)], 'Miroir sans échanger gauche et droite': [miroir(False)], 'Échelle x 0,5': [affine(np.eye(2) * .5)],
         'Échelle x 2': [affine(np.eye(2) * 2)], 'Translation (100 ; 50) pixels': [affine(np.eye(2), (100, 50))]} | {f'Roulis {d}°': [rot(d), rot(-d)] for d in (5, 10, 20)}
    print('| Condition | Rappel [95 %] | Écart | Vidéos sans chute touchées [95 %] | Écart |\n|---|---|---|---|---|')
    for n, fs in C.items():
        q = [B.mesurer(f)[0]['modele'] for f in fs]; b = dict(q[0], **{k: np.concatenate([x[k] for x in q]) for k in ('detectee', 'touchee')})      # roulis : moyenne des deux sens
        if n == 'Référence': T = b
        r = out[n] = resume(b, None if n == 'Référence' else T); ligne(n, r)
        if 'd' in r['detectee']: u, w = r['detectee']['dic'], r['touchee']['dic']; r['verdict'] = 'dégrade' if u[1] < 0 or w[0] > 0 else 'robuste' if u[0] <= 0 <= u[1] and w[0] <= 0 <= w[1] else 'indéterminé'
    return out


# ---------------------------------------------------------------- 3. importance par permutation
def importance(a):
    """On échange un bloc (points ou tranche de temps) entre fenêtres d'une même scène et on mesure la baisse d'AP. 5 tirages, 3 graines."""
    from sklearn.metrics import average_precision_score
    B = Banc(a.modeles); m = ~B.court; X, y, g, sc = B.X[m], (B.y[m] == 0).astype(int), B.g[m], B.sc[m]; scenes = sorted(set(sc)); rng = np.random.default_rng(0); P = {}
    K = {'reference': None, 'tete': np.s_[:, :, 0:5], 'bras': np.s_[:, :, 5:11], 'hanches': np.s_[:, :, 11:13], 'jambes': np.s_[:, :, 13:17], 'confiance': np.s_[..., 2]} | {f'temps_{i + 1}': np.s_[:, 8 * i:8 * i + 8] for i in range(4)}
    for k in range(3):
        for n, bloc in K.items():
            for _ in range(5 if bloc else 1):
                p = np.zeros(len(y))
                for s in scenes:
                    i = np.where(sc == s)[0]; x = X[i].copy(); j = rng.permutation(len(i))
                    if bloc: x[bloc] = X[i][j][bloc]
                    p[i] = B.E.predire(B.M[s, k], B.torch.as_tensor(x, device=B.E.DEV))[:, 0]
                P.setdefault(n, [[], [], []])[k].append(p)
    ap = lambda n, i: np.array([np.mean([average_precision_score(y[i], p[i]) for p in q]) for q in P[n]]); tout, l2 = np.arange(len(y)), np.where(sc != 'ur')[0]
    vs = sorted(set(g)); ou = {v: np.where(g == v)[0] for v in vs}; r = np.random.default_rng(1); T = [np.concatenate([ou[v] for v in r.choice(vs, len(vs))]) for _ in range(100)]
    ref = ap('reference', tout); rt = [ap('reference', i).mean() for i in T]; out = dict(AP=ref.mean(), AP_le2i=ap('reference', l2).mean(), blocs={})
    print(f"AP de référence {ref.mean():.3f} ; sur les 4 scènes de Le2i {out['AP_le2i']:.3f}\n| Bloc | Baisse d'AP [95 %] | Baisse, Le2i seul |\n|---|---|---|")
    for n in list(K)[1:]:
        d = np.percentile([q - ap(n, i).mean() for q, i in zip(rt, T)], [2.5, 97.5]); b = out['blocs'][n] = dict(baisse=(ref - ap(n, tout)).mean(), ic=list(d), le2i=out['AP_le2i'] - ap(n, l2).mean())
        print(f"| {n} | {b['baisse']:.3f} [{d[0]:.3f} ; {d[1]:.3f}] | {b['le2i']:.3f} |", flush=True)
    _, y0, g0, t0, ch, _ = cache(); i = np.where(y0 == 0)[0]; pos = np.array([[ch[g0[j]][q] - t0[j] + 1.5 for j in i] for q in (0, 1)]); out['position_chute_s'] = np.median(pos, 1).tolist()
    print('Place de la chute dans les fenêtres « chute » (médianes) : début {:.2f} s, fin {:.2f} s'.format(*out['position_chute_s'])); return out


# ---------------------------------------------------------------- 4. calibration
def calibration(a):
    """P(chute) est-elle une probabilité ? Température ajustée sur les 4 autres scènes (NLL), par graine."""
    from scipy.optimize import minimize_scalar
    import src.evaluation.evaluate as EV
    P, y, g, t, ch, sc = cache(); yb = (y == 0).astype(float); p = P[..., 0].astype(float); e = 1e-6; lg = lambda q: np.log(np.clip(q, e, 1 - e) / (1 - np.clip(q, e, 1 - e))); sg = lambda z: 1 / (1 + np.exp(-z))
    bac = lambda q: np.minimum((q * 10).astype(int), 9); brier = lambda q, u: np.mean((q - u) ** 2); nll = lambda q, u: -np.mean(u * np.log(np.clip(q, e, 1)) + (1 - u) * np.log(np.clip(1 - q, e, 1)))
    def ece(q, u): b = bac(q); return sum((b == k).mean() * abs(q[b == k].mean() - u[b == k].mean()) for k in range(10) if (b == k).any())
    Q = np.zeros_like(p); T = {}
    for k in range(3):
        for s in sorted(set(sc)): i = sc != s; z = lg(p[k, i]); T[f'{s}:{k}'] = c = minimize_scalar(lambda c: nll(sg(z / c), yb[i]), bounds=(.2, 20), method='bounded').x; Q[k, ~i] = sg(lg(p[k, ~i]) / c)
    M = dict(ece=ece, brier=brier, nll=nll); moy = lambda f, q, i=slice(None): float(np.mean([f(x[i], yb[i]) for x in q]))
    vs = sorted(set(g)); ou = {v: np.where(g == v)[0] for v in vs}; r = np.random.default_rng(0); B, F9 = [], []
    for _ in range(1000): i = np.concatenate([ou[vs[j]] for j in r.choice(len(vs), len(vs))]); B.append([moy(f, Q, i) - moy(f, p, i) for f in M.values()]); h = p[:, i] >= .9; F9.append(np.broadcast_to(yb[i], h.shape)[h].mean())
    ic = np.percentile(B, [2.5, 97.5], axis=0); out = dict(temperature=T, mesures={n: dict(brut=moy(f, p), temperature=moy(f, Q), ic=ic[:, j].tolist()) for j, (n, f) in enumerate(M.items())}, brier_constant=brier(yb.mean(), yb))
    print('| Mesure | Brut | Température | Écart, 95 % |\n|---|---|---|---|')
    for n, q in out['mesures'].items(): print(f"| {n} | {q['brut']:.4f} | {q['temperature']:.4f} | {q['temperature'] - q['brut']:+.4f} [{q['ic'][0]:+.4f} ; {q['ic'][1]:+.4f}] |")
    out['ece_scene'] = {s: [moy(ece, p, sc == s), moy(ece, Q, sc == s)] for s in sorted(set(sc))}; print('ECE par scène (brut, température)', {s: [round(x, 3) for x in q] for s, q in out['ece_scene'].items()}, '\nT', {s: round(x, 2) for s, x in T.items()})
    out['fiabilite'] = {n: [[float(q[bac(q) == k].mean()), float(np.tile(yb, (3, 1))[bac(q) == k].mean()), int((bac(q) == k).sum())] for k in range(10)] for n, q in (('brut', p), ('temperature', Q))}
    h = p >= .9; faux = h & (y != 0); ur = faux & (sc == 'ur')
    out['p90'] = dict(n=int(h.sum()), vraies=int((h & (y == 0)).sum()), ic=np.percentile(F9, [2.5, 97.5]).tolist(), fausses_ur=int(ur.sum()), fausses={EV.CLASSES[c]: int((faux & (y == c)).sum()) for c in range(1, 6)}); print('P >= 0,9 :', out['p90'])
    out['seuils'] = {}
    for s in (.5, .7, .9):
        for n, q in (('brut', p), ('temperature', Q)): v = resume(EV.par_video(np.pad(q[..., None], ((0, 0), (0, 0), (0, 5))), y, g, t, ch, s)); out['seuils'][f'{n}@{s}'] = v; ligne(f'seuil {s}, {n}', v)
    return out


# ---------------------------------------------------------------- 5. matrice de confusion
def confusion(a):
    """Classe la plus probable de chaque graine, sans seuil ; moyenne des 3 matrices."""
    import src.evaluation.evaluate as EV
    P, y, *_ = cache(); M = np.mean([EV.confusion(y, p.argmax(1)) for p in P], 0); N = 100 * M / M.sum(1, keepdims=True)
    print('| Réel | ' + ' | '.join(EV.CLASSES) + ' | n |\n|' + '---|' * 8)
    for c, l, n in zip(EV.CLASSES, N, M.sum(1)): print(f'| {c} | ' + ' | '.join(f'{x:.1f}' for x in l) + f' | {n:.0f} |')
    print(f'Exactitude : {100 * M.trace() / M.sum():.1f} %'); return dict(N=N, n=M.sum(1), exactitude=M.trace() / M.sum())


# ---------------------------------------------------------------- 6. puissance statistique
def wilson(p, n, z=1.96): c, h = p + z * z / (2 * n), z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)); return [100 * (c - h) / (1 + z * z / n), 100 * min(1, (c + h) / (1 + z * z / n))]


def puissance(a):
    """Quel écart entre deux modèles nos 118 chutes peuvent-elles établir ? q = part des vidéos où les deux modèles divergent.
    Une étude simulée « réussit » si l'intervalle à 95 % par vidéo de la différence exclut 0 (règle de statistiques.py)."""
    warnings.filterwarnings('ignore')
    from scipy.stats import norm
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from compare_decision import charger_squelettes, decisions
    from src.decision.decider import Reglages, signaux
    from src.evaluation.evaluate import intervalle, par_video, scene
    from src.preprocess.windows import make_windows
    from statistiques import mesures
    PG, y, g, t, ch, sc = cache(); PT = cache('Transformer')[0]; sks = charger_squelettes(D / 'skeletons', set(g) | set(ch)); X = np.zeros((len(y), 32, 17, 3), np.float32); lr = np.zeros(len(y))
    for v in dict.fromkeys(g): X[g == v] = [w[1] for w in make_windows(*sks[v][:2])]
    Z = mesures(X); c = (y == 0).astype(int)
    for s in sorted(set(sc)): i = sc != s; lr[~i] = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=.1, max_iter=3000, class_weight='balanced')).fit(Z[i], c[i]).predict_proba(Z[~i])[:, 1]
    PL = np.pad(lr[None, :, None], ((0, 0), (0, 0), (0, 5))); V = {'GRU': PG, 'Transformer': PT, 'Régression': PL}; B = {n: par_video(P, y, g, t, ch, .5) for n, P in V.items()}; nF, nN = len(B['GRU']['chutes']), len(B['GRU']['sans_chute']); out = dict(q={}, ecart={})
    for n in ('Transformer', 'Régression'):
        out['ecart'][n] = resume(B['GRU'], B[n]); ligne(f'GRU, écart avec {n}', out['ecart'][n]); out['q'][n] = [float(abs(B['GRU'][k].mean(0) - B[n][k].mean(0)).mean()) for k in ('detectee', 'touchee')]
    print(f'{nF} chutes, {nN} vidéos sans chute ; divergence (chutes, sans chute)', {n: [round(x, 3) for x in q] for n, q in out['q'].items()}); rng = np.random.default_rng(0)
    def reussite(n, d, q, sim=2000, nb=500):
        if d > q: return float('nan')                           # l'écart ne peut pas dépasser la part de vidéos où les modèles divergent
        k = rng.multinomial(n, [(q + d) / 2, (q - d) / 2, 1 - q], sim); ok = 0
        for m in k: b = rng.multinomial(n, m / n, nb); lo, hi = np.percentile(b[:, 0] - b[:, 1], [2.5, 97.5]); ok += lo > 0 or hi < 0
        return ok / sim
    minimal = lambda n, q: next((d for d in range(1, 41) if reussite(n, d / 100, q) >= .8), None); z = norm.ppf(.975), norm.ppf(.8); requis = lambda q: int(np.ceil(((z[0] * q ** .5 + z[1] * (q - .03 ** 2) ** .5) / .03) ** 2))
    out['erreur_type_1'] = {q: reussite(nF, 0, q) for q in (.1, .2)}; print('Sans écart réel, part de conclusions fausses :', out['erreur_type_1'])
    print('| Divergence q | Écart minimal établi 8 fois sur 10, 118 chutes | Chance d\'établir un gain de 3 points | Chutes nécessaires pour 3 points |\n|---|---|---|---|'); out['table'] = {}
    for q in sorted({.05, .1, .15, .2, *(round(x[0], 3) for x in out['q'].values())}): r = out['table'][q] = [minimal(nF, q), reussite(nF, .03, q), requis(q)]; print(f'| {100 * q:.1f} % | {r[0]} points | {100 * r[1]:.0f} % | {r[2]} |', flush=True)
    out['minimal_sans_chute'] = {round(x[1], 3): minimal(nN, x[1]) for x in out['q'].values()}; print('Écart minimal, vidéos sans chute :', out['minimal_sans_chute']); out['scenes'] = {}
    for s in sorted(set(sc)):
        i = [j for j, v in enumerate(B['GRU']['chutes']) if scene(v) == s]; b = B['GRU']['detectee'][:, i]
        out['scenes'][s] = dict(n=len(i), rappel=100 * b.mean(), tirage=[100 * x for x in intervalle(b)], wilson=wilson(b.mean(), len(i))); print(s, out['scenes'][s])
    seuils = [.05, .1, .15, .2, .3, .4, .5, .6, .7, .8, .85, .9, .93, .95, .97, .98, .99, .995, .999]; C = {n: {s: par_video(V[n], y, g, t, ch, s) for s in seuils} for n in ('GRU', 'Régression')}; out['fixe'] = {}
    out['courbes'] = {n: [[s, float(b['touchee'].sum(1).mean()), 100 * b['detectee'].mean()] for s, b in q.items()] for n, q in C.items()}
    for k in (10, 15, 20):                                      # seuil choisi sur les données notées : optimiste pour les deux modèles
        s = {n: max((s for s in seuils if q[s]['touchee'].sum(1).mean() <= k), key=lambda s: q[s]['detectee'].mean(), default=None) for n, q in C.items()}
        if None in s.values(): print(f'{k} touchées au plus : seuils {s}, impossible pour un des modèles'); continue
        r = out['fixe'][k] = dict(seuils=s, regression=resume(C['Régression'][s['Régression']]), gru=resume(C['GRU'][s['GRU']], C['Régression'][s['Régression']])); ligne(f'{k} touchées au plus, GRU moins régression {s}', r['gru'])
    sig = {v: signaux(sk, fps, Reglages()) for v, (sk, fps, _) in sks.items()}; app = par_video(PG, y, g, t, ch, .5, [decisions(p, g, t, sks, Reglages(), sig) for p in PG])
    out['application_moins_regression_06'] = resume(app, C['Régression'][.6]); ligne('GRU + second regard, écart avec régression au seuil 0,6', out['application_moins_regression_06']); return out


# ---------------------------------------------------------------- 7. entraînement
def entrainement(a):
    """Relit les essais de scripts/etude_reglages.py. Chaque variante (graine 0) est comparée à la référence (graine 0) sur les mêmes 10 paires de scènes retirées."""
    E = {}; heures = 0; tot = 0
    for f in sorted(glob.glob(f'{a.essais}/*.npz')):
        with np.load(f) as z:
            heures += float(z['secondes']) / 3600; tot += 1
            if not pathlib.Path(f).name.startswith('selection__'): continue
            c, ep = z['courbes'], int(z['epoque']); ap = c[:, 4]; E.setdefault(str(z['nom']), {})['+'.join(z['retrait']), int(z['graine'])] = dict(
                epoque=ep, ecart_fin=c[-1, 2] - c[-1, 1], ecart_garde=c[ep - 1, 2] - c[ep - 1, 1], ap=ap[ep - 1], e90=int(c[np.argmax(ap >= ap.min() + .9 * (ap.max() - ap.min())), 0]), s=float(z['secondes']), par=int(z['parametres']), fini=ep < len(c))
    assert E, f'aucun essai dans {a.essais}'
    ref = E['reference']; L = [v for q in E.values() for v in q.values()]; out = dict(essais=tot, heures=heures, avant_la_fin=np.mean([v['fini'] for v in L]), epoque_mediane=np.median([v['epoque'] for v in ref.values()]), epoque_max=max(v['epoque'] for v in ref.values()), lignes={}); rng = np.random.default_rng(0)
    print(f"{tot} essais, {heures:.2f} h de GPU ; époque gardée avant la dernière : {100 * out['avant_la_fin']:.0f} % ; référence, médiane {out['epoque_mediane']}, maximum {out['epoque_max']}")
    print('| Réglage | Paramètres | Époque gardée | Époque où l\'AP atteint 90 % de sa montée | Écart des pertes, dernière époque | Écart des pertes, époque gardée | AP validation, époque gardée | Secondes |\n|' + '---|' * 8)
    for n in ('lr=0.0003', 'lr=0.003', 'h=32', 'h=64', 'reference', 'h=256', 'couches=1', 'couches=3'):
        q = E[n]; r = out['lignes'][n] = dict(par=next(iter(q.values()))['par'])
        for k in ('epoque', 'e90', 'ecart_fin', 'ecart_garde', 'ap', 's'):
            r[k] = dict(v=np.mean([v[k] for v in q.values()]))
            if n != 'reference': d = np.array([v[k] - ref[p, 0][k] for (p, _), v in q.items()]); r[k] |= dict(d=d.mean(), ic=np.percentile(d[rng.integers(0, len(d), (5000, len(d)))].mean(1), [2.5, 97.5]))
        m = lambda k, f: format(r[k]['v'], f) + (f" ({r[k]['d']:+.3g} [{r[k]['ic'][0]:+.3g} ; {r[k]['ic'][1]:+.3g}])" if 'd' in r[k] else '')
        print(f"| {n} | {r['par']} | {m('epoque', '.1f')} | {m('e90', '.1f')} | {m('ecart_fin', '.2f')} | {m('ecart_garde', '.2f')} | {m('ap', '.3f')} | {m('s', '.1f')} |")
    return out


# ---------------------------------------------------------------- figures
def figures(a):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.ticker import FuncFormatter
    V, F, G, O = '#087443', '#153D2C', '#758D7A', '#D9822B'; img = pathlib.Path(a.images); img.mkdir(parents=True, exist_ok=True); fr = FuncFormatter(lambda x, _: f'{x:.6g}'.replace('.', ',').replace('-', '\u2212'))
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.titlesize': 10, 'axes.titlecolor': F, 'axes.axisbelow': True})
    lire = lambda n: json.loads((a.sortie / f'{n}.json').read_text(encoding='utf-8')) if (a.sortie / f'{n}.json').exists() else None
    def fin(fig, nom): fig.tight_layout(); fig.savefig(img / nom, dpi=200, facecolor='white'); plt.close(fig); print(img / nom)
    if q := lire('pose'):
        q = {n: r for n, r in q.items() if r}; fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.1)); x = np.arange(len(q)); lab = ['Genoux,\nchevilles\ncachés' if 'Genoux' in n else n.replace(' ', '\n', 1) for n in q]
        for b, k, t in ((ax[0], 'detectee', 'Chutes détectées (%)'), (ax[1], 'touchee', 'Vidéos sans chute touchées (%)')):
            for j, (w, c, l) in enumerate((('modele', O, 'Modèle seul'), ('second', V, 'Avec le second regard'))):
                v = np.array([r[w][k]['v'] for r in q.values()]); i = np.array([r[w][k]['ic'] for r in q.values()]).T; b.errorbar(x + .22 * j - .11, v, yerr=[v - i[0], i[1] - v], fmt='so'[j], color=c, ms=4.5, lw=1.4, capsize=2, label=l)
            b.set(title=t, ylim=(0, 102)); b.set_xticks(x, lab, fontsize=6.2); b.grid(axis='y', color='#D9E2DB', lw=.6)
        ax[0].legend(frameon=False, loc='lower left', fontsize=8); fin(fig, 'robustesse_pose.png')
    if q := lire('camera'):
        q = [(n, r) for n, r in q.items() if 'verdict' in r][::-1]; fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.3), sharey=True); C = {'robuste': V, 'dégrade': O, 'indéterminé': G}; M = {'robuste': 'o', 'dégrade': 's', 'indéterminé': '^'}
        for b, k, t in ((ax[0], 'detectee', 'Rappel : écart (points)'), (ax[1], 'touchee', 'Vidéos touchées : écart (points)')):
            for i, (n, r) in enumerate(q): e = r[k]; b.errorbar(e['d'], i, xerr=[[max(0, e['d'] - e['dic'][0])], [max(0, e['dic'][1] - e['d'])]], fmt=M[r['verdict']], color=C[r['verdict']], capsize=2, ms=5, lw=1.5)
            b.axvline(0, color=F, lw=1, zorder=0); b.set_title(t); b.grid(axis='x', color='#D9E2DB', lw=.6); b.xaxis.set_major_formatter(fr)
        ax[0].set_yticks(range(len(q)), [n.replace(' sans échanger gauche et droite', ', gauche/droite\nnon échangées').replace('x ', '× ').replace('Translation (100 ; 50) pixels', 'Translation') for n, _ in q], fontsize=8)
        ax[1].legend(handles=[plt.Line2D([], [], marker=M[c], ls='', color=C[c], label={'robuste': "aucun effet établi", 'dégrade': 'dégradation établie', 'indéterminé': 'indéterminé'}[c]) for c in C if any(r['verdict'] == c for _, r in q)], frameon=False, fontsize=8, loc='lower right'); fin(fig, 'robustesse_camera.png')
    if q := lire('importance'):
        fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9), sharey=True)
        for b, ks, ls, t in ((ax[0], ('tete', 'bras', 'hanches', 'jambes', 'confiance'), ('Tête\n(5 points)', 'Bras\n(6 points)', 'Hanches\n(2 points)', 'Jambes\n(4 points)', 'Confiance'), 'Par partie du corps'), (ax[1], [f'temps_{i}' for i in (1, 2, 3, 4)], ('0 à 0,75 s', '0,75 à 1,5 s', '1,5 à 2,25 s', '2,25 à 3 s'), 'Par moment de la fenêtre')):
            r = [q['blocs'][k] for k in ks]; v = np.array([z['baisse'] for z in r]); i = np.array([z['ic'] for z in r]).T; b.bar(range(len(v)), v, yerr=[v - i[0], i[1] - v], color=[V if z['ic'][0] > 0 else G for z in r], ecolor=O, capsize=3)
            b.axhline(0, color=F, lw=.8); b.set_xticks(range(len(v)), ls, fontsize=7.5); b.set_title(t); b.yaxis.set_major_formatter(fr)
        ax[0].set_ylabel("Baisse d'AP"); fin(fig, 'importance.png')
    if q := lire('calibration'):
        fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.1)); b = ax[0]; b.plot([0, 1], [0, 1], '--', color=G, label='Calibration parfaite')
        for n, c, m, l in (('brut', O, 's', 'Sortie brute'), ('temperature', V, 'o', 'Avec température')): z = np.array(q['fiabilite'][n]); b.plot(z[:, 0], z[:, 1], m + '-', color=c, ms=4.5, label=l)
        b.set(title='Courbe de fiabilité', xlabel='P(chute) annoncée', ylabel='Part réelle de chutes', xlim=(0, 1), ylim=(0, 1)); b.legend(frameon=False, fontsize=8); b = ax[1]; x = np.arange(5)
        for j, (c, l) in enumerate(((O, 'Sortie brute'), (V, 'Avec température'))): b.bar(x + .4 * j - .2, [z[j] for z in q['ece_scene'].values()], .38, color=c, label=l)
        b.set_xticks(x, [NOMS[s] for s in q['ece_scene']], fontsize=7.5); b.set_title('Erreur de calibration (ECE) par scène'); b.legend(frameon=False, fontsize=8)
        for b in (ax[0].xaxis, ax[0].yaxis, ax[1].yaxis): b.set_major_formatter(fr)
        fin(fig, 'calibration.png')
    if q := lire('confusion'):
        n = ['chute', 'au sol\naprès chute', "s'asseoir", 'se pencher', "s'allonger", 'autre']; fig, b = plt.subplots(figsize=(6, 4.4)); N = np.array(q['N']); b.imshow(N, cmap=LinearSegmentedColormap.from_list('v', ['#FFFFFF', V]), vmin=0, vmax=100, aspect='auto')
        for i in range(6):
            for j in range(6): b.text(j, i, f'{N[i, j]:.0f}', ha='center', va='center', color='white' if N[i, j] > 55 else F, fontweight='bold' if i == j else None)
        b.set_xticks(range(6), n, fontsize=8); b.set_yticks(range(6), [f'{c} ({k:.0f})' for c, k in zip(n, q['n'])], fontsize=8); b.set(xlabel='Classe prédite', ylabel='Classe réelle (fenêtres)', title='En % de la classe réelle, moyenne de 3 graines'); fin(fig, 'confusion.png')


ANALYSES = dict(pose=pose, camera=camera, importance=importance, calibration=calibration, confusion=confusion, puissance=puissance, entrainement=entrainement)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('analyses', nargs='+', choices=[*ANALYSES, 'tout', 'figures'])
    a.add_argument('--modeles', default=str(D / 'modeles_hors_scene')); a.add_argument('--essais', default=str(R.parent / 'etude_reglages' / 'resultats_kaggle' / 'etude' / 'essais'))
    a.add_argument('--sortie', type=pathlib.Path, default=D / 'analyses'); a.add_argument('--images', default=str(R / 'docs' / 'figures')); sys.stdout.reconfigure(encoding='utf-8'); a = a.parse_args(); a.sortie.mkdir(parents=True, exist_ok=True)
    for n in ANALYSES if 'tout' in a.analyses else a.analyses:
        if n == 'figures': figures(a); continue
        print(f'\n=== {n}', flush=True); r = ANALYSES[n](a); (a.sortie / f'{n}.json').write_text(json.dumps(r, ensure_ascii=False, indent=1, default=lambda o: o.tolist()), encoding='utf-8')


if __name__ == '__main__': main()
