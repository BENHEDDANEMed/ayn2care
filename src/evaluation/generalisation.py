"""Évaluation V2 : « un jeu entier laissé de côté », seuil choisi sur les autres jeux, comparaison appariée de plusieurs modèles.

Mêmes règles d'événement que B1 (`evaluate.py`), avec trois différences nécessaires pour de nouveaux jeux de données :
- le jeu et la cadence viennent du fichier : `evaluate.charger` suppose que tout ce qui n'est pas Le2i est UR Fall à 30 img/s ;
- une vidéo peut contenir PLUSIEURS chutes (`lire_chutes` ne garde que la dernière) ;
- une alarme n'est « tardive » que dans les `TARDIVE_S` secondes après une chute ; plus loin, elle est fausse (vidéos longues).

Fichier de prédictions (.npz) : `P` (graines, N, 6), `y`, `group` (vidéo), puis `t` (centre des fenêtres en secondes) ou `cf` + `fps`, et `dataset`.
Facultatif : `scene`, `sujet` (unité du tirage au hasard ; la vidéo sinon). Les anciens fichiers hors-pli (`GRU`, `Transformer`, `cf`) sont acceptés.
"""
import csv
from collections import defaultdict
import numpy as np
from src.evaluation.evaluate import FPS_SOURCE, TOL_S, alarmes, chute_non_datee, scene, source

TARDIVE_S = 10.0
SEUILS = np.r_[np.arange(.05, .95, .05), .95, .97, .98, .99, .995, .999, .9995, .9998, .9999, .99995, .99998, .99999, .999999]      # fixe, jamais tirée des scores : elle ne doit rien savoir du jeu noté


def lire_evenements(chemin):
    """events.csv -> {vidéo: [(début, fin), ...]} en secondes, toutes les chutes de chaque vidéo."""
    out = defaultdict(list)
    with open(chemin, newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f): out[r['video_id']].append((float(r['start']) / float(r['fps']), float(r['end']) / float(r['fps'])))
    return {v: sorted(c) for v, c in out.items()}


def charger(chemin, arch=None):
    """-> dict(P, y, group, t, dataset {vidéo: jeu}, scene {vidéo: scène}, unite {vidéo: sujet ou vidéo})."""
    with np.load(chemin) as z: d = {k: z[k] for k in z.files}
    cle = arch or 'P'
    if cle not in d: raise ValueError(f'{chemin} : pas de prédictions « {cle} » (présent : {sorted(d)})')
    P = d[cle]; P = P[None] if P.ndim == 2 else P; g = d['group'].astype(str); ancien = 'dataset' not in d
    if P.shape[1:] != (len(g), 6): raise ValueError(f'P doit être (graines, {len(g)}, 6), reçu {P.shape}')
    if not np.isfinite(P).all(): raise ValueError('prédictions manquantes : tous les jeux ont-ils été évalués ?')
    if ancien and not all(v.startswith(('le2i', 'ur')) for v in set(g)): raise ValueError('champ `dataset` absent : obligatoire hors Le2i et UR Fall')
    if 't' in d: t = d['t'].astype(float)
    elif 'fps' in d: t = d['cf'] / d['fps']
    elif ancien: t = d['cf'] / np.array([FPS_SOURCE[source(v)] for v in g])
    else: raise ValueError('donner `t` (secondes), ou `cf` et `fps` : la cadence ne se devine pas')
    ds = np.array([source(v) for v in g]) if ancien else d['dataset'].astype(str); champ = lambda k, defaut: d[k].astype(str) if k in d else defaut
    par = lambda k, a: _par_video(g, a, k)
    return dict(P=P, y=d['y'].astype(int), group=g, t=t, dataset=par('dataset', ds), scene=par('scene', champ('scene', np.array([scene(v) for v in g]) if ancien else ds)),
                unite=par('sujet', np.char.add(np.char.add(ds, ':'), champ('sujet', g))))


def _par_video(g, a, nom):
    paires = set(zip(g, a)); out = dict(paires)
    if len(out) != len(paires): raise ValueError(f'`{nom}` change à l\'intérieur d\'une même vidéo')
    return out


def juger(al, chutes):
    """Alarmes d'une vidéo et ses chutes -> (chutes détectées, fausses alarmes, tardives). Une alarme peut couvrir deux chutes proches."""
    touche = lambda a, c: a[0] <= c[1] + TOL_S and a[1] >= c[0] - TOL_S
    det = [any(touche(a, c) for a in al) for c in chutes]; reste = [a for a in al if not any(touche(a, c) for c in chutes)]
    tard = sum(any(c[1] + TOL_S < a[0] <= c[1] + TARDIVE_S for c in chutes) for a in reste)
    return det, len(reste) - tard, tard


def tableaux(d, chutes, videos=None, seuils=SEUILS):
    """-> dict : par seuil, graine et vidéo, chutes détectées `det` et fausses alarmes `fausses` ; par vidéo, `n` chutes, jeu, unité.
    `videos` = {vidéo: jeu} à évaluer : une vidéo sans aucune fenêtre y compte aussi (chute manquée, ou vidéo sans alarme)."""
    base = dict(d['dataset']) | {v: source(v) for v in chutes if v not in d['dataset'] and v.startswith(('le2i', 'ur'))} if videos is None else dict(videos)
    inconnues = set(chutes) - set(base)
    if videos is None and inconnues: raise ValueError(f'jeu inconnu pour {len(inconnues)} vidéo(s) de chute sans fenêtre, ex. {sorted(inconnues)[0]} : donner la liste des vidéos')
    vs = sorted(v for v in base if not chute_non_datee(v, chutes)); idx = defaultdict(list)
    for i, v in enumerate(d['group']): idx[v].append(i)
    det, fausses = np.zeros((2, len(seuils), len(d['P']), len(vs)))
    for j, v in enumerate(vs):
        i = np.array(idx.get(v, []), int); i = i[np.argsort(d['t'][i])]
        for g, P in enumerate(d['P']):
            for s, q in enumerate(seuils): dt, fa, _ = juger(alarmes(d['t'][i], P[i, 0], q), chutes.get(v, [])); det[s, g, j] = sum(dt); fausses[s, g, j] = fa
    n = np.array([len(chutes.get(v, [])) for v in vs])
    return dict(videos=vs, n=n, det=det, fausses=fausses, jeu=np.array([base[v] for v in vs]), unite=np.array([d['unite'].get(v, f'{base[v]}:{v}') for v in vs]), seuils=np.asarray(seuils))


def rappel(T, s, m): return T['det'][s][:, m].sum(1).mean() / max(T['n'][m].sum(), 1)
def touchees(T, s, m): m = m & (T['n'] == 0); return (T['fausses'][s][:, m] > 0).mean() if m.any() else float('nan')


def seuils_hors_jeu(T, budget, par='jeu'):
    """Pour chaque jeu : seuil au meilleur rappel parmi ceux qui touchent au plus `budget` des vidéos sans chute, mesuré sur les AUTRES jeux.
    Si aucun ne tient le budget : le plus haut, et `comparer` le signale (`budget_tenu`)."""
    out = {}
    for j in sorted(set(T[par])):
        m = T[par] != j
        if not (m & (T['n'] == 0)).any() or not T['n'][m].any(): raise ValueError(f'sans « {j} », il ne reste pas à la fois des chutes et des vidéos sans chute')
        ok = [s for s in range(len(T['seuils'])) if touchees(T, s, m) <= budget]; out[j] = max(ok, key=lambda s: (rappel(T, s, m), s)) if ok else len(T['seuils']) - 1
    return out


def au_seuil(T, choix, par='jeu'):
    """Résultat par vidéo, moyenne des graines, au seuil choisi pour son jeu -> (chutes détectées, vidéo sans chute touchée)."""
    s = np.array([choix[j] for j in T[par]]); v = np.arange(len(s)); return T['det'][s, :, v].mean(1), (T['fausses'][s, :, v] > 0).mean(1) * (T['n'] == 0)


def tirages(T, n=5000, graine=0):
    """Poids (n, vidéos) : on tire les UNITÉS (sujet, sinon vidéo) avec remise, à l'intérieur de chaque jeu."""
    r = np.random.default_rng(graine); W = np.zeros((n, len(T['n'])))
    for j in sorted(set(T['jeu'])):
        m = np.where(T['jeu'] == j)[0]; u, k = np.unique(T['unite'][m], return_inverse=True); W[:, m] = r.multinomial(len(u), np.full(len(u), 1 / len(u)), n)[:, k]
    return W


def taux(x, base, W):
    """Σ x / Σ base, puis sa distribution sous les tirages W."""
    with np.errstate(invalid='ignore', divide='ignore'): return x.sum() / base.sum(), (W @ x) / (W @ base)


def holm(p):
    """Valeurs p corrigées pour le nombre de comparaisons."""
    p = np.asarray(p, float); o = np.argsort(p); q = np.empty(len(p)); q[o] = np.minimum(1, np.maximum.accumulate(p[o] * np.arange(len(p), 0, -1))); return q


def comparer(tables, budget=.2, par='jeu', n=5000):
    """{nom: tableaux} dont le premier est la référence -> lignes par modèle, et différences appariées sur les mêmes vidéos."""
    noms = list(tables); R = tables[noms[0]]
    for k in noms[1:]:
        if tables[k]['videos'] != R['videos'] or (tables[k]['n'] != R['n']).any(): raise ValueError(f'« {k} » n\'a pas les mêmes vidéos que « {noms[0]} » : comparaison impossible')
    W = tirages(R, n); neg = (R['n'] == 0).astype(float); lignes, dist = {}, {}; ic = lambda b: tuple(np.nanpercentile(b, [2.5, 97.5]))
    for k in noms:
        T = tables[k]; choix = seuils_hors_jeu(T, budget, par); d, f = au_seuil(T, choix, par); (r, br), (t, bt) = taux(d, R['n'], W), taux(f, neg, W); dist[k] = (d, br, bt, r, t)
        lignes[k] = dict(rappel=r, ic_rappel=ic(br), touchees=t, ic_touchees=ic(bt), seuils={j: float(T['seuils'][s]) for j, s in choix.items()},
                         touchees_ailleurs={j: float(touchees(T, s, T[par] != j)) for j, s in choix.items()},
                         jeux={j: (taux(d * (T[par] == j), R['n'] * (T[par] == j), W[:1])[0], taux(f * (T[par] == j), neg * (T[par] == j), W[:1])[0]) for j in choix})
        lignes[k]['budget_tenu'] = {j: x <= budget for j, x in lignes[k]['touchees_ailleurs'].items()}
    diffs, d0 = [], dist[noms[0]]; tenu = lambda k: all(lignes[k]['budget_tenu'].values())
    for k in noms[1:]:
        d, br, bt, r, t = dist[k]; e = dict(nom=k, rappel=r - d0[3], ic_rappel=ic(br - d0[1]), touchees=t - d0[4], ic_touchees=ic(bt - d0[2]),
                                            gagnees=[v for v, a, b in zip(R['videos'], d, d0[0]) if a - b > .5], perdues=[v for v, a, b in zip(R['videos'], d, d0[0]) if b - a > .5])
        for m, b in (('rappel', br - d0[1]), ('touchees', bt - d0[2])): e['p_' + m] = min(1, 2 * max(min(np.nanmean(b <= 0), np.nanmean(b >= 0)), 1 / n))
        diffs.append(e)
    for m in ('rappel', 'touchees'):
        for e, q in zip(diffs, holm([e['p_' + m] for e in diffs])): e['p_' + m] = float(q)
    for e in diffs:
        mieux_r, mieux_t = e['p_rappel'] < .05 and e['rappel'] > 0, e['p_touchees'] < .05 and e['touchees'] < 0
        e['verdict'] = 'pas de verdict : budget non tenu' if not (tenu(noms[0]) and tenu(e['nom'])) else 'adopter' if (mieux_r and e['touchees'] <= 0) or (mieux_t and e['rappel'] >= 0) else 'compromis à décider ensemble' if mieux_r or mieux_t else 'garder la référence (gain non établi)'
    return lignes, diffs


def verifier(lignes, empreintes=None, gestes=('s_asseoir', 'se_pencher_ramasser', 's_allonger_volontaire'), min_jeux=2):
    """Contrôle du découpage. `lignes` : dicts video, dataset, sujet, role ('entrainement' ou 'test_verrouille'), classes ('a|b').
    `empreintes` = {vidéo: empreinte du contenu} pour trouver les copies. -> liste d'erreurs (vide = rien trouvé)."""
    err = []; vus = defaultdict(set); roles = {}; exiges = {'entrainement', 'test_verrouille'}
    for l in lignes:
        if l['role'] not in exiges: err.append(f"rôle inconnu « {l['role']} » : {l['video']}")
        if l['video'] in roles: err.append(f"vidéo citée deux fois : {l['video']}")
        roles[l['video']] = l['role']; vus['jeu', l['dataset']].add(l['role'])
        if l.get('sujet') not in (None, '', '-1'): vus['sujet', f"{l['dataset']}:{l['sujet']}"].add(l['role'])
    err += [f'{k[0]} dans l\'entraînement ET dans le test verrouillé : {k[1]}' for k, r in sorted(vus.items()) if len(r & exiges) > 1]
    copies = defaultdict(list)
    for v, h in (empreintes or {}).items():
        if v in roles: copies[h].append(v)
    err += [f"vidéos identiques : {', '.join(sorted(c))}" for c in copies.values() if len(c) > 1]
    for c in gestes:
        j = {l['dataset'] for l in lignes if l['role'] == 'entrainement' and c in l['classes'].split('|')}
        if len(j) < min_jeux: err.append(f"geste « {c} » présent dans {len(j)} jeu(x) d'entraînement ({', '.join(sorted(j)) or 'aucun'}) : jamais appris quand ce jeu est laissé de côté")
    if 'test_verrouille' not in roles.values(): err.append('aucun test verrouillé')
    return err
