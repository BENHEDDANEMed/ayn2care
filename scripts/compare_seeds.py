"""Compare deux jeux de fenêtres (ex. squelettes nano vs moyen) sur plusieurs graines.
Usage : python scripts/compare_seeds.py nano=data/processed/oof_seeds_nano.npz moyen=data/processed/oof_seeds_m.npz [Transformer|GRU]
Pour chaque graine : AUC chute/reste + rappel par vidéo et fausses alarmes/h à plusieurs seuils ; affiche moyenne ± écart-type."""
import sys, numpy as np
from sklearn.metrics import roc_auc_score
sys.path.insert(0, __file__.rsplit('scripts', 1)[0] + 'scripts')
from postprocess import video_stats
args = [a for a in sys.argv[1:] if '=' in a]; arch = next((a for a in sys.argv[1:] if '=' not in a), 'Transformer')
for tag, path in (a.split('=', 1) for a in args):
    d = np.load(path, allow_pickle=True); S, y, g, cf = d[arch], d['y'], d['group'], d['cf']; idx = np.arange(len(y)); out = {}
    for P in S:
        out.setdefault('AUC', []).append(roc_auc_score(y == 0, P[:, 0]))
        for t in (.3, .5, .7):
            nf, dt, fa, h = video_stats(P, y, g, cf, idx, t, 1, 0, None)
            out.setdefault(f'rappel@{t}', []).append(dt / nf); out.setdefault(f'fa/h@{t}', []).append(fa / h)
    print(f'{tag:6s} {arch} ({len(S)} graines)'); [print(f'   {k:10s} {np.mean(v):7.3f} ± {np.std(v):.3f}   par graine: {np.round(v, 3).tolist()}') for k, v in out.items()]
