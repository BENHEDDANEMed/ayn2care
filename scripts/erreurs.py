"""B3 : pourquoi chaque chute est-elle manquée, et d'où viennent les fausses alarmes ? Modèle actuel (GRU + vitesse, hors-pli, 3 graines) + second regard.
Usage : python scripts/erreurs.py [--csv sortie.csv]

Causes, testées dans cet ordre (la première vraie est retenue) :
1. clip court : moins de 3 s, aucune fenêtre ;
2. sans fenêtre utile : la pose est trop souvent perdue, aucune fenêtre n'est centrée à moins de 1 s de la chute ;
3. modèle muet : des fenêtres existent, mais P(chute) reste sous 0,5 ; « bassin peu visible » si le bassin manque sur plus de la moitié de la chute ;
4. annulée : le modèle a alarmé, le second regard a annulé ;
5. hors délai : le système alerte, mais l'instant tombe hors de [début - 1 s ; fin + 1 s]."""
import argparse, collections, csv, pathlib, re, sys
import numpy as np
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); sys.path.insert(0, str(R / 'scripts'))
from compare_decision import charger_squelettes, decisions
from src.decision.decider import Reglages, signaux
from src.evaluation.evaluate import TOL_S, WIN_S, charger, chute_non_datee, lire_chutes, scene
D = R / 'data' / 'processed'


def cause(d, f, t, p, ev, duree, bassin):
    """-> None si la chute est détectée, sinon la cause."""
    proche = lambda e: d - TOL_S <= e['debut_s'] <= f + TOL_S
    if any(e['statut'] == 'confirme' and proche(e) for e in ev): return None
    if not len(t): return 'clip court' if duree < WIN_S else 'sans fenêtre utile'
    ici = (t >= d - TOL_S) & (t <= f + TOL_S)
    if not ici.any(): return 'sans fenêtre utile'
    if p[ici].max() < .5: return 'modèle muet, bassin peu visible' if bassin < .5 else 'modèle muet, bassin visible'
    return 'annulée par le second regard' if any(e['statut'] == 'annule' and proche(e) for e in ev) else 'hors délai'


def activites():
    """{vidéo: classe annotée} pour les vidéos sans chute."""
    with open(R / 'data' / 'annotations' / 'annotations.csv', encoding='utf-8') as f: A = {(r['source'], r['scene'], r['name']): r['classe'] for r in csv.DictReader(f)}
    with open(D / 'manifest.csv', encoding='utf-8') as f: M = {r['id']: r['path'] for r in csv.DictReader(f)}
    return {v: A.get(('le2i', p.split('imvia/')[1].split('/')[0], p.split('/')[-1][:-4]) if v.startswith('le2i') else ('ur_fall', 'ur', p.split('/')[-1]), 'inconnue') for v, p in M.items()}


def main():
    a = argparse.ArgumentParser(); a.add_argument('--csv'); a = a.parse_args(); P, y, g, t = charger(D / 'oof_seeds_nano_vit.npz', 'GRU'); ch = lire_chutes(D / 'events.csv')
    sks = charger_squelettes(D / 'skeletons', set(g) | set(ch)); sig = {v: signaux(sk, fps, Reglages()) for v, (sk, fps, _) in sks.items()}; dec = [decisions(p, g, t, sks, Reglages(), sig) for p in P]; L = []
    for v, (d, f) in sorted(ch.items()):
        sk, fps, _ = sks[v]; i = np.where(g == v)[0]; T = np.arange(len(sk)) / fps; vu = (np.nan_to_num(sk[:, 11:13, 2]) >= .3).any(1); part = lambda a, b: float(vu[(T >= a) & (T <= b)].mean()) if ((T >= a) & (T <= b)).any() else float('nan')
        c = [cause(d, f, t[i], p[i, 0], e[v], len(sk) / fps, part(d, f)) for p, e in zip(P, dec)]; ici = i[(t[i] >= d - TOL_S) & (t[i] <= f + TOL_S)]
        L.append(dict(video=v, scene=scene(v), debut_s=round(d, 2), duree_chute_s=round(f - d, 2), bassin_visible=round(part(d, f), 2), p_max=round(float(P[:, ici, 0].max(1).mean()), 2) if len(ici) else '',
                      manquee=sum(x is not None for x in c), cause=collections.Counter(x for x in c if x).most_common(1)[0][0] if any(c) else '', causes=c))
    n = len(P); tot = collections.Counter(x for l in L for x in l['causes'] if x); print(f"{len(L)} chutes datées, {sum(tot.values()) / n:.1f} manquées en moyenne\n\n| Cause | Chutes manquées (moyenne des {n} graines) |\n|---|---|")
    for k, m in tot.most_common(): print(f'| {k} | {m / n:.1f} |')
    print('\n| Groupe | Chutes | Rappel |\n|---|---|---|'); rap = lambda s: 1 - sum(l['manquee'] for l in s) / n / len(s)
    b = [l for l in L if l['cause'] != 'clip court']
    for nom, s in [(f'scène {s}', [l for l in L if l['scene'] == s]) for s in sorted({l['scene'] for l in L})] + [('bassin visible sur au moins la moitié de la chute *', [l for l in b if l['bassin_visible'] >= .5]), ('bassin visible sur moins de la moitié *', [l for l in b if l['bassin_visible'] < .5])]:
        print(f'| {nom} | {len(s)} | {rap(s):.0%} |')
    print('\n\\* hors clips courts\n\nManquées par au moins 2 graines sur 3 :\n\n| Vidéo | Cause | Bassin visible | P(chute) max |\n|---|---|---|---|')
    for l in sorted(L, key=lambda l: (l['cause'], l['video'])):
        if l['manquee'] >= 2: print(f"| {l['video'].replace('_cam0_rgb', '')[:46]} | {l['cause']} | {l['bassin_visible']:.0%} | {l['p_max']} |")
    act = activites(); N = [v for v in dict.fromkeys(g) if v not in ch and not chute_non_datee(v, ch)]; fa = collections.defaultdict(lambda: [0, 0, 0, collections.Counter()])
    for v in N:
        q = fa[('UR Fall' if scene(v) == 'ur' else 'Le2i', act[v])]; q[0] += 1; i = np.where(g == v)[0]
        for p, e in zip(P, dec): ok = [x for x in e[v] if x['statut'] == 'confirme']; q[1] += p[i, 0].max() >= .5; q[2] += bool(ok); q[3].update(x['raison'] for x in ok[:1])
    print('\n| Base | Activité | Vidéos | Touchées, modèle seul | Touchées, second regard | Raison principale |\n|---|---|---|---|---|---|')
    for (s, k), (m, x, z, r) in sorted(fa.items(), key=lambda q: -q[1][2]): print(f"| {s} | {k} | {m} | {x / n:.1f} | {z / n:.1f} | {r.most_common(1)[0][0] if r else '-'} |")
    r = collections.Counter(); bon = collections.Counter()
    for e in dec:
        for v in sks:
            for x in e[v]:
                if x['statut'] == 'confirme' and not chute_non_datee(v, ch): r[x['raison']] += 1; bon[x['raison']] += v in ch and ch[v][0] - TOL_S <= x['debut_s'] <= ch[v][1] + TOL_S
    print('\n| Raison de l\'alerte | Alertes (par graine) | Part juste |\n|---|---|---|')
    for k, m in r.most_common(): print(f'| {k} | {m / n:.1f} | {bon[k] / m:.0%} |')
    if a.csv:
        with open(a.csv, 'w', newline='', encoding='utf-8') as f: w = csv.DictWriter(f, [k for k in L[0] if k != 'causes'], extrasaction='ignore'); w.writeheader(); w.writerows(L)


if __name__ == '__main__': main()
