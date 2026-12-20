"""Erreur d'instant sur UR Fall, mesurée par rapport à l'arrivée au sol (seule date vraiment annotée).

Mêmes règles que src/evaluation/evaluate.py (prédictions hors-pli, seuil 0,5) ; seule la date de référence change.
`events_officiel.csv` = sortie de scripts/ur_dates_officielles.py.

Lancer : python scripts/ur_erreur_sol.py data/processed/oof_seeds_nano_vit.npz events_officiel.csv
"""
import sys
import numpy as np
sys.path.insert(0, '.')
from src.evaluation.evaluate import charger, lire_chutes, evaluer, alarmes, scene, TOL_S

FPS_UR = 30.0


def main(oof, events):
    P, y, g, t = charger(oof, 'GRU')
    chutes = lire_chutes(events)
    sol = {v: f + 1 / FPS_UR for v, (d, f) in chutes.items() if v.startswith('ur')}   # première image « au sol »
    vur = [v for v in sorted(set(g) | set(chutes)) if scene(v) == 'ur']
    for nom, ref in (('début officiel', chutes), ('arrivée au sol', chutes | {v: (s, s) for v, s in sol.items()})):
        rs = [evaluer(p, y, g, t, ref, .5, vur) for p in P]
        print(f"{nom} : erreur médiane {np.mean([r['erreur_instant_s'] for r in rs]):.2f} s, "
              f"rappel à ± 1 s {np.mean([r['rappel_date'] for r in rs]):.1%}")
    e = []                                                      # signe : négatif = annoncé avant le sol
    for p in P:
        for v, s in sol.items():
            d, f = chutes[v]; i = np.where(g == v)[0]; i = i[np.argsort(t[i])]
            bonnes = [a for a in alarmes(t[i], p[i, 0], .5) if a[0] <= f + TOL_S and a[1] >= d - TOL_S]
            if bonnes: e.append(min((a[2] - s for a in bonnes), key=abs))
    e = np.array(e)
    print(f'écart signé au sol : moyenne {e.mean():.2f} s, médiane {np.median(e):.2f} s, avant le sol {np.mean(e < 0):.0%}, '
          f'à ± 1 s {np.sum(abs(e) <= 1)} sur {len(e)} détections ({np.mean(abs(e) <= 1):.0%}), {len(P)} graines')


if __name__ == '__main__':
    main(*sys.argv[1:3])
