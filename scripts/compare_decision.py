"""B2 : premier regard seul contre premier + second regard, sur les prédictions hors-pli et les squelettes bruts.
Usage : python scripts/compare_decision.py <oof_seeds.npz> <events.csv> <dossier squelettes> [--arch GRU] [--rappel-min 0.9]

Réglage IMBRIQUÉ : pour chaque scène, les réglages sont choisis sur les autres scènes, puis évalués sur elle.
Critère : le moins de fausses alarmes parmi les réglages qui gardent le rappel minimal ; sinon le meilleur rappel."""
import argparse, itertools, pathlib, sys
from dataclasses import asdict
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from src.decision.decider import Reglages, decider, signaux
from src.evaluation.evaluate import WIN_S, charger, chute_non_datee, evaluer, lire_chutes, scene

INF = float('inf')
GRILLE = [Reglages(seuil=s, angle_droit=a, lente_s=l, perdu_s=q)
          for s, a, l, q in itertools.product((.3, .5, .7, .9), (20.0, 30.0, 45.0), (5.0, INF), (2.0, INF))]
COMPTES = ['chutes', 'detectees', 'datees', 'fausses', 'videos_sans_chute', 'videos_fausse_alarme', 'heures']


def charger_squelettes(dossier, videos):
    out = {}
    for v in videos:
        f = pathlib.Path(dossier) / f'{v}.npz'
        if f.exists():
            with np.load(f) as z: out[v] = (z['sk'], float(z['fps']), tuple(z['size']))
    return out


def decisions(P, group, t, sks, reglages, sig):
    out = {}
    for v, (sk, fps, size) in sks.items():
        i = np.where(group == v)[0]; i = i[np.argsort(t[i])]
        out[v] = decider(P[i], t[i], np.minimum(t[i] + WIN_S / 2, (len(sk) - 1) / fps), sk, fps, size, reglages, sig[v])
    return out


def total(rs):
    s = {k: sum(r[k] for r in rs) for k in COMPTES}; s['delais'] = [r['delai_s'] for r in rs if np.isfinite(r['delai_s'])]; return s

def choisir(scores, rappel_min):
    """scores = {indice de réglage: total} -> indice retenu."""
    rappel = lambda i: scores[i]['detectees'] / max(scores[i]['chutes'], 1); ok = [i for i in scores if rappel(i) >= rappel_min]
    return min(ok, key=lambda i: (scores[i]['fausses'], -rappel(i))) if ok else max(scores, key=lambda i: (rappel(i), -scores[i]['fausses']))


def comparer(P, y, group, t, chutes, sks, rappel_min=.9, grille=GRILLE):
    """-> (lignes de résultats {nom: [total par graine]}, réglages retenus {scène: [Reglages par graine]})."""
    videos = sorted(v for v in set(group) | set(chutes) | set(sks) if not chute_non_datee(v, chutes))
    # la grille ne change ni historique_s, ni gel_s, ni descente_doute : les signaux sont communs à tous les réglages
    assert len({(g.historique_s, g.gel_s, g.descente_doute) for g in [Reglages(), *grille]}) == 1
    sig = {v: signaux(sk, fps, Reglages()) for v, (sk, fps, _) in sks.items()}
    scenes = {s: [v for v in videos if scene(v) == s] for s in sorted({scene(v) for v in videos})}
    res, retenus = {'Premier regard seul (0,5)': [], 'Second regard, réglages par défaut': [], 'Second regard, réglage imbriqué': []}, {s: [] for s in scenes}
    for p in P:
        ev = lambda d, vs: evaluer(p, y, group, t, chutes, .5, vs, d)
        res['Premier regard seul (0,5)'].append(total([ev(None, vs) for vs in scenes.values()]))
        res['Second regard, réglages par défaut'].append(total([ev(decisions(p, group, t, sks, Reglages(), sig), vs) for vs in scenes.values()]))
        par = [{s: ev(d, vs) for s, vs in scenes.items()} for d in (decisions(p, group, t, sks, g, sig) for g in grille)]; choix = []
        for s in scenes:
            k = choisir({i: total([r[a] for a in scenes if a != s]) for i, r in enumerate(par)}, rappel_min) if len(scenes) > 1 else 0
            choix.append(par[k][s]); retenus[s].append(grille[k])
        res['Second regard, réglage imbriqué'].append(total(choix))
    return res, retenus


def main():
    a = argparse.ArgumentParser(); a.add_argument('oof'); a.add_argument('events'); a.add_argument('squelettes'); a.add_argument('--arch', default='GRU')
    a.add_argument('--rappel-min', type=float, default=.9); a = a.parse_args()
    P, y, group, t = charger(a.oof, a.arch); chutes = lire_chutes(a.events); videos = set(group) | set(chutes)
    sks = charger_squelettes(a.squelettes, videos); manque = sorted(videos - set(sks))
    if manque: sys.exit(f'{len(manque)} squelettes introuvables, comparaison impossible (ex. {manque[:3]})')
    res, retenus = comparer(P, y, group, t, chutes, sks, a.rappel_min)
    print(f'{a.arch}, {len(P)} graine(s), {len(sks)} vidéos\n\n| Variante | Rappel | Rappel à ± 1 s | Fausses alarmes/h | Vidéos sans chute touchées | Délai |\n|---|---|---|---|---|---|')
    for n, rs in res.items():
        m = lambda f: (np.mean([f(r) for r in rs]), np.std([f(r) for r in rs])); c = lambda r: max(r['chutes'], 1)
        rap, fa = m(lambda r: r['detectees'] / c(r)), m(lambda r: r['fausses'] / r['heures']); d = [x for r in rs for x in r['delais']]
        print(f"| {n} | {rap[0]:.1%} ± {rap[1]:.1%} | {m(lambda r: r['datees'] / c(r))[0]:.1%} | {fa[0]:.0f} ± {fa[1]:.0f} | "
              f"{m(lambda r: r['videos_fausse_alarme'])[0]:.1f}/{rs[0]['videos_sans_chute']} | {np.mean(d) if d else float('nan'):.1f} s |")
    print('\nRéglages retenus par scène (graine 0) :')
    for s, g in retenus.items(): print(f'  {s} :', {k: v for k, v in asdict(g[0]).items() if v != asdict(Reglages())[k]} or 'par défaut')


if __name__ == '__main__':
    main()
