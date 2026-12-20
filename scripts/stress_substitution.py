"""A8 (test de substitution) : fausses alarmes du modèle sur les vidéos SANS chute où la personne prend une position basse
(s'allonger, s'asseoir, se pencher), à partir des prédictions hors-pli (chaque vidéo prédite par un modèle qui n'a pas vu sa scène).
Compare aux vidéos calmes (classe 'autre' seule). Ne couvre PAS la prière : cas non testé.
Usage : python scripts/stress_substitution.py [data/processed/oof_seeds_nano_vit.npz] [GRU|Transformer]"""
import sys, re, csv, numpy as np
sys.path.insert(0, __file__.rsplit('scripts', 1)[0] + 'scripts')
from postprocess import video_stats
path = next((a for a in sys.argv[1:] if a.endswith('.npz')), 'data/processed/oof_seeds_nano_vit.npz'); arch = next((a for a in sys.argv[1:] if not a.endswith('.npz')), 'GRU')
d = np.load(path, allow_pickle=True); S, y, g, cf = d[arch], d['y'], d['group'], d['cf']; NAMES = ['chute', 'après-chute', 'assis', 'pencher', 'allongé', 'autre']
vids = {v: np.where(g == v)[0] for v in np.unique(g)}
# vidéos sans chute : absentes de events.csv (une vidéo de chute peut n'avoir aucune fenêtre 'chute') et pas une chute non datée d'UR Fall
with open('data/processed/events.csv', newline='', encoding='utf-8') as f: chutes = {r['video_id'] for r in csv.DictReader(f)}      # sortie d'A4b, non versionnée
nofall = {v: i for v, i in vids.items() if v not in chutes and not re.search(r'_fall_\d+', v)}
def kind(i):
    c = np.bincount(y[i], minlength=6); low = [k for k in (4, 2, 3) if c[k]]
    return 'calme' if not low else NAMES[max(low, key=lambda k: c[k])]
def src(v): return 'UR' if v.startswith('ur') else 'Le2i'
groups = {}
for v, i in nofall.items(): groups.setdefault(f'{kind(i)} ({src(v)})', []).append(v)
print(f'{arch}, {len(S)} graines, {len(nofall)} vidéos sans chute sur {len(vids)}')
for t in (.5, .7):
    print(f'\n--- seuil {t} ---\n{"groupe":16s} {"vidéos":>6s} {"heures":>7s} {"alarmes":>8s} {"fausses alarmes/h (moy ± écart)":>32s} {"vidéos avec alarme":>20s}')
    for name, vs in sorted(groups.items(), key=lambda kv: not kv[0].startswith('calme')):
        idx = np.concatenate([nofall[v] for v in vs]); r = []; vid = []; na = []
        for P in S:
            _, _, fa, h = video_stats(P, y, g, cf, idx, t, 1, 0, None); r.append(fa / h); na.append(fa)
            vid.append(sum(video_stats(P, y, g, cf, nofall[v], t, 1, 0, None)[2] > 0 for v in vs))
        print(f'{name:16s} {len(vs):6d} {h:7.3f} {np.mean(na):8.1f} {np.mean(r):>22.0f} ± {np.std(r):4.0f}   {np.mean(vid):10.1f}/{len(vs)}')
    low = [v for n, vs in groups.items() if not n.startswith('calme') for v in vs]; idx = np.concatenate([nofall[v] for v in low]); r = [video_stats(P, y, g, cf, idx, t, 1, 0, None) for P in S]
    print(f'{"POSITIONS BASSES (total)":10s} {len(low)} vidéos : {np.mean([x[2] / x[3] for x in r]):.0f} ± {np.std([x[2] / x[3] for x in r]):.0f} fausses alarmes/h')
