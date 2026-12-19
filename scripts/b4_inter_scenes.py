"""B4 : test entre scènes. Chaque scène est évaluée par des modèles entraînés sur les 4 autres (prédictions hors-pli).
Le pli « ur » est aussi un test entre bases : entraînement sur Le2i seul, test sur UR Fall.
Mêmes règles que B1 (src/evaluation/evaluate.py) : rappel sur TOUTES les chutes datées. Premier regard à 0,5, puis second regard (B2).
Usage : python scripts/b4_inter_scenes.py   (lit data/processed/ : oof_seeds_nano_vit.npz, events.csv, skeletons/)"""
import sys, pathlib, numpy as np
from sklearn.metrics import roc_auc_score
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from src.evaluation.evaluate import charger, evaluer, lire_chutes, scene, chute_non_datee
from src.decision.decider import Reglages, signaux
from compare_decision import charger_squelettes, decisions

D = ROOT / 'data' / 'processed'
P, y, group, t = charger(D / 'oof_seeds_nano_vit.npz', 'GRU'); chutes = lire_chutes(D / 'events.csv')
videos = sorted(v for v in set(group) | set(chutes) if not chute_non_datee(v, chutes))
sks = charger_squelettes(D / 'skeletons', videos); assert len(sks) == len(videos), f'{len(videos) - len(sks)} squelettes manquants'
sig = {v: signaux(sk, fps, Reglages()) for v, (sk, fps, _) in sks.items()}
dec = [decisions(p, group, t, sks, Reglages(), sig) for p in P]
sc_fen = np.array([scene(v) for v in group])

pct = lambda x: f'{np.mean(x):.1%} ± {np.std(x):.1%}'
print('| Scène testée | Fenêtres des autres scènes / de la scène | Chutes | Vidéos sans chute | AUC | Rappel (modèle) | Vidéos touchées | Rappel (+ second regard) | Vidéos touchées | FA/h modèle -> + second regard |')
print('|---' * 10 + '|')
for s in sorted({scene(v) for v in videos}) + ['TOUTES']:
    vs = [v for v in videos if s == 'TOUTES' or scene(v) == s]
    m = np.ones(len(y), bool) if s == 'TOUTES' else sc_fen == s
    a = [evaluer(p, y, group, t, chutes, .5, vs) for p in P]
    b = [evaluer(p, y, group, t, chutes, .5, vs, d) for p, d in zip(P, dec)]
    auc = [roc_auc_score(y[m] == 0, p[m, 0]) for p in P]
    moy = lambda rs, k: np.mean([r[k] for r in rs])
    print(f"| {s} | {'—' if s == 'TOUTES' else f'{(~m).sum()} / {m.sum()}'} | {a[0]['chutes']} | {a[0]['videos_sans_chute']} | {np.mean(auc):.3f} ± {np.std(auc):.3f} | "
          f"{pct([r['rappel'] for r in a])} | {moy(a, 'videos_fausse_alarme'):.1f} | {pct([r['rappel'] for r in b])} | {moy(b, 'videos_fausse_alarme'):.1f} | "
          f"{moy(a, 'fausses_par_h'):.0f} -> {moy(b, 'fausses_par_h'):.0f} |")
