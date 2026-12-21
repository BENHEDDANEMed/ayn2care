"""Compare des modèles sur des jeux jamais vus, à budget de fausses alarmes égal.
Usage : python scripts/comparer_modeles.py REF=fichier.npz[:ARCH] NOM=fichier.npz[:ARCH] ... --evenements events.csv [--budget 0.2] [--par jeu|scene] [--json sortie.json]
Exemple actuel : python scripts/comparer_modeles.py GRU=data/processed/oof_seeds_nano_vit.npz:GRU Transformer=data/processed/oof_seeds_nano_vit.npz:Transformer --evenements data/processed/events.csv --par scene

Règles fixées avant de comparer : seuil choisi sur les autres jeux (jamais sur celui qu'on note) ; mêmes vidéos ; tirage par sujet ou vidéo ;
correction de Holm ; « adopter » seulement si un gain est établi sans perdre sur l'autre mesure. Le premier modèle est la référence."""
import argparse, json, pathlib, sys
import numpy as np
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from src.evaluation.evaluate import scene
from src.evaluation.generalisation import charger, comparer, lire_evenements, tableaux


def main():
    a = argparse.ArgumentParser(); a.add_argument('modeles', nargs='+'); a.add_argument('--evenements', required=True); a.add_argument('--budget', type=float, default=.2)
    a.add_argument('--par', choices=['jeu', 'scene'], default='jeu'); a.add_argument('--json'); a = a.parse_args(); ch = lire_evenements(a.evenements); T = {}
    for m in a.modeles:
        nom, f = m.split('=', 1); f, arch = f.rsplit(':', 1) if '.npz:' in f else (f, None); d = charger(f, arch); T[nom] = tableaux(d, ch)
        if a.par == 'scene': T[nom]['scene'] = np.array([d['scene'].get(v, scene(v)) for v in T[nom]['videos']])
    lignes, diffs = comparer(T, a.budget, a.par); t0 = next(iter(T.values())); pc = lambda q: f'[{100 * q[0]:.1f} ; {100 * q[1]:.1f}]'
    print(f"{t0['n'].sum()} chutes, {(t0['n'] == 0).sum()} vidéos sans chute, budget {a.budget:.0%} de vidéos sans chute touchées, une valeur de « {a.par} » laissée de côté\n")
    print('| Modèle | Rappel [95 %] | Vidéos sans chute touchées [95 %] |\n|---|---|---|')
    for k, l in lignes.items(): print(f"| {k} | {100 * l['rappel']:.1f} % {pc(l['ic_rappel'])} | {100 * l['touchees']:.1f} % {pc(l['ic_touchees'])} |")
    print(f'\n| Modèle | {a.par} jamais vu | Seuil choisi ailleurs | Rappel | Vidéos sans chute touchées |\n|---|---|---|---|---|'); v = lambda x: '—' if np.isnan(x) else f'{100 * x:.1f} %'
    for k, l in lignes.items():
        for j, (r, t) in l['jeux'].items(): print(f"| {k} | {j} | {l['seuils'][j]:.3g} | {v(r)} | {v(t)} |")
    if diffs: print(f'\nDifférences avec {a.modeles[0].split("=")[0]}, en points\n| Modèle | Rappel [95 %] | p | Vidéos touchées [95 %] | p | Chutes gagnées / perdues | Verdict |\n|---|---|---|---|---|---|---|')
    for e in diffs: print(f"| {e['nom']} | {100 * e['rappel']:+.1f} {pc(e['ic_rappel'])} | {e['p_rappel']:.3f} | {100 * e['touchees']:+.1f} {pc(e['ic_touchees'])} | {e['p_touchees']:.3f} | {len(e['gagnees'])} / {len(e['perdues'])} | {e['verdict']} |")
    if any(e['perdues'] for e in diffs): print('\nChutes perdues :'); [print(f"- {e['nom']} : {', '.join(e['perdues'])}") for e in diffs if e['perdues']]
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f: json.dump(dict(budget=a.budget, par=a.par, modeles=lignes, differences=diffs), f, indent=1, ensure_ascii=False, default=float)


if __name__ == '__main__': main()
