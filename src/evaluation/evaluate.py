"""B1 : métriques du détecteur, calculées sur les prédictions hors-pli (jamais sur le modèle final).

Usage : python -m src.evaluation.evaluate <oof_seeds.npz> <events.csv> [--arch GRU] [--seuils 0.3,0.5,0.7,0.9] [--json sortie.json]

Règles :
- une alarme = une suite de fenêtres consécutives avec P(chute) >= seuil ;
- chute détectée = une alarme touche [début - 1 s, fin + 1 s] ; chute datée = instant estimé à ± 1 s du début réel ;
- rappel sur TOUTES les chutes datées de events.csv : une chute sans fenêtre (squelette perdu) est une chute ratée ;
- alarme qui commence après fin + 1 s dans une vidéo de chute = « tardive » : ni détection, ni fausse alarme ;
- précision par événement = chutes détectées / (chutes détectées + fausses alarmes) ; F1 = moyenne harmonique avec le rappel ;
- ± = écart entre graines seulement ; [ ; ] = intervalle à 95 % par tirage des VIDÉOS, celui à citer ;
- toute autre alarme est fausse ; les vidéos de chute sans date (UR Fall) sont exclues et comptées à part.
"""
import argparse, csv, json, re
import numpy as np

CLASSES = ['chute', 'au_sol_apres_chute', 's_asseoir', 'se_pencher_ramasser', 's_allonger_volontaire', 'autre']
WIN_S = 3.0          # durée d'une fenêtre (src/preprocess/windows.py)
TOL_S = 1.0          # tolérance du sujet : rappel à ± 1 s
ECART_MAX_S = 0.8    # au-delà, deux fenêtres ne sont pas consécutives (pas normal : 0,48 à 0,53 s)
FPS_SOURCE = {'le2i': 25.0, 'ur': 30.0}      # `cf` est un indice d'image de la vidéo d'origine


def source(video): return 'le2i' if video.startswith('le2i') else 'ur'
def scene(video):
    m = re.search(r'le2i_(.+?)_video', video); return m.group(1) if m else 'ur'
def chute_non_datee(video, chutes): return video not in chutes and re.search(r'_fall_\d+', video) is not None


def lire_chutes(chemin):
    """events.csv -> {vidéo: (début, fin)} en secondes."""
    with open(chemin, newline='', encoding='utf-8') as f:
        return {r['video_id']: (float(r['start']) / float(r['fps']), float(r['end']) / float(r['fps'])) for r in csv.DictReader(f)}


def alarmes(t, p, seuil):
    """Temps triés et P(chute) -> liste d'alarmes (premier centre, dernier centre, instant estimé, confiance)."""
    out, cur = [], []
    def fermer():
        if cur:
            i = np.array(cur); out.append((float(t[i[0]]), float(t[i[-1]]), float(np.average(t[i], weights=p[i])), float(p[i].max())))
    for i in range(len(t)):
        if cur and (p[i] < seuil or t[i] - t[cur[-1]] > ECART_MAX_S): fermer(); cur = []
        if p[i] >= seuil: cur.append(i)
    fermer(); return out


def evaluer(P, y, group, t, chutes, seuil, videos=None, decisions=None):
    """P (N, 6), y (N,), group (N,) identifiants, t (N,) centres en secondes. `videos` limite l'évaluation (ex. une scène).
    `decisions` = {vidéo: événements de decider} : seules les alertes confirmées comptent, à la place du seuil."""
    group = np.asarray(group).astype(str); present = set(group)
    vs = sorted(videos if videos is not None else present | set(chutes))
    r = dict(chutes=0, detectees=0, datees=0, sans_fenetre=0, fausses=0, tardives=0, videos_sans_chute=0, videos_fausse_alarme=0, exclues=0, heures=0.0)
    erreurs, delais, ratees = [], [], []
    for v in vs:
        if chute_non_datee(v, chutes): r['exclues'] += 1; continue
        i = np.where(group == v)[0]; i = i[np.argsort(t[i])]; al = alarmes(t[i], P[i, 0], seuil) if decisions is None else [
            (e['debut_s'], e['debut_s'], e['debut_s'], e['confiance'], e['t_alerte_s']) for e in decisions.get(v, []) if e['statut'] == 'confirme']
        if len(i): r['heures'] += (t[i[-1]] - t[i[0]] + WIN_S) / 3600
        if v not in chutes:
            r['videos_sans_chute'] += 1; r['fausses'] += len(al); r['videos_fausse_alarme'] += bool(al); continue
        d, f = chutes[v]; r['chutes'] += 1; r['sans_fenetre'] += not len(i)
        bonnes = [a for a in al if a[0] <= f + TOL_S and a[1] >= d - TOL_S]
        r['tardives'] += sum(a[0] > f + TOL_S for a in al); r['fausses'] += sum(a[1] < d - TOL_S for a in al)
        if not bonnes: ratees.append(v); continue
        r['detectees'] += 1; e = min((a[2] - d for a in bonnes), key=abs); erreurs.append(abs(e)); r['datees'] += abs(e) <= TOL_S
        if decisions is not None: delais.append(max(0.0, bonnes[0][4] - f)); continue
        # la prédiction existe à la fin de la fenêtre, soit 1,5 s après son centre
        i0 = i[(P[i, 0] >= seuil) & (t[i] >= d - TOL_S) & (t[i] <= f + TOL_S)]
        delais.append(max(0.0, float(t[i0[0]] if len(i0) else bonnes[0][0]) + WIN_S / 2 - f))
    n = max(r['chutes'], 1)
    pr = r['detectees'] / max(r['detectees'] + r['fausses'], 1); r.update(precision=pr, f1=2 * r['detectees'] / max(r['chutes'] + r['detectees'] + r['fausses'], 1))
    r.update(rappel=r['detectees'] / n, rappel_date=r['datees'] / n, fausses_par_h=r['fausses'] / r['heures'] if r['heures'] else float('nan'),
             erreur_instant_s=float(np.median(erreurs)) if erreurs else float('nan'), delai_s=float(np.median(delais)) if delais else float('nan'), ratees=ratees)
    return r


def par_video(P, y, group, t, chutes, seuil, decisions=None):
    """P (graines, N, 6) -> {'detectee': (graines, chutes datées), 'touchee': (graines, vidéos sans chute), 'fausses': (graines, toutes)}.
    `decisions` : une par graine. Base des intervalles : l'unité indépendante est la vidéo, pas la fenêtre."""
    vs = sorted(set(np.asarray(group).astype(str)) | set(chutes)); F, N = [v for v in vs if v in chutes], [v for v in vs if v not in chutes and not chute_non_datee(v, chutes)]
    d = [[evaluer(p, y, group, t, chutes, seuil, [v], None if decisions is None else decisions[g]) for v in F + N] for g, p in enumerate(P)]; n = len(F)
    col = lambda k, a: np.array([[r[k] for r in l[a]] for l in d], float)
    return dict(detectee=col('detectees', slice(0, n)), touchee=col('videos_fausse_alarme', slice(n, None)), fausses=col('fausses', slice(None)), chutes=F, sans_chute=N)


def intervalle(x, n=5000, graine=0):
    """Intervalle à 95 % de la moyenne de x (graines, vidéos), en retirant les vidéos au hasard avec remise."""
    m = np.asarray(x, float).mean(0); r = np.random.default_rng(graine)
    return tuple(float(q) for q in np.percentile(m[r.integers(0, len(m), (n, len(m)))].mean(1), [2.5, 97.5])) if len(m) else (float('nan'),) * 2


def confusion(y, pred):
    """Lignes = classe réelle, colonnes = classe prédite."""
    m = np.zeros((6, 6), int); np.add.at(m, (np.asarray(y), np.asarray(pred)), 1); return m


def charger(chemin, arch):
    """Fichier hors-pli -> (graines, N, 6), y, group, t en secondes."""
    d = np.load(chemin); P = d[arch]; P = P[None] if P.ndim == 2 else P; g = d['group'].astype(str)
    assert np.isfinite(P).all(), 'prédictions manquantes : toutes les scènes ont-elles été évaluées ?'
    return P, d['y'].astype(int), g, d['cf'] / np.array([FPS_SOURCE[source(v)] for v in g])


def rapport(P, y, group, t, chutes, seuils):
    """Moyenne ± écart-type sur les graines, par seuil puis par scène (au seuil 0,5)."""
    cles = ['rappel', 'rappel_date', 'fausses_par_h', 'erreur_instant_s', 'delai_s', 'videos_fausse_alarme', 'precision', 'f1']
    ms = lambda rs, k: (float(np.nanmean([r[k] for r in rs])), float(np.nanstd([r[k] for r in rs])))
    toutes = set(group) | set(chutes); out = dict(graines=len(P), seuils={}, scenes={})
    for s in seuils:
        rs = [evaluer(p, y, group, t, chutes, s) for p in P]
        out['seuils'][s] = {k: ms(rs, k) for k in cles} | {k: rs[0][k] for k in ('chutes', 'sans_fenetre', 'videos_sans_chute', 'exclues', 'heures')}
        v = par_video(P, y, group, t, chutes, s); out['seuils'][s] |= dict(ic_rappel=intervalle(v['detectee']), ic_touchees=intervalle(v['touchee']))
    for sc in sorted({scene(v) for v in toutes}):
        rs = [evaluer(p, y, group, t, chutes, .5, [v for v in toutes if scene(v) == sc]) for p in P]
        out['scenes'][sc] = {k: ms(rs, k) for k in cles} | {k: rs[0][k] for k in ('chutes', 'videos_sans_chute')}
    out['confusion'] = confusion(y, P.mean(0).argmax(1)).tolist(); return out


def main():
    a = argparse.ArgumentParser(); a.add_argument('oof'); a.add_argument('events'); a.add_argument('--arch', default='GRU')
    a.add_argument('--seuils', default='0.3,0.5,0.7,0.9'); a.add_argument('--json'); a = a.parse_args()
    r = rapport(*charger(a.oof, a.arch), lire_chutes(a.events), [float(s) for s in a.seuils.split(',')])
    s0 = next(iter(r['seuils'].values()))
    print(f"{a.arch}, {r['graines']} graine(s) | {s0['chutes']} chutes datées dont {s0['sans_fenetre']} sans aucune fenêtre | "
          f"{s0['videos_sans_chute']} vidéos sans chute | {s0['exclues']} chutes non datées présentes et exclues (les 8 d'UR Fall sont absentes du fichier hors-pli) | {s0['heures']:.2f} h\n")
    ligne = lambda n, m: (f"| {n} | {m['rappel'][0]:.1%} ± {m['rappel'][1]:.1%} | {m['rappel_date'][0]:.1%} | {m['erreur_instant_s'][0]:.2f} s | "
                          f"{m['delai_s'][0]:.1f} s | {m['fausses_par_h'][0]:.0f} ± {m['fausses_par_h'][1]:.0f} | {m['videos_fausse_alarme'][0]:.1f}/{m['videos_sans_chute']} |")
    for titre, d in (('Seuil', r['seuils']), ('Scène (seuil 0,5)', r['scenes'])):
        print(f'| {titre} | Rappel | Rappel à ± 1 s | Erreur d\'instant | Délai | Fausses alarmes/h | Vidéos sans chute touchées |\n|---|---|---|---|---|---|---|')
        for n, m in d.items(): print(ligne(n, m))
        print()
    print("| Seuil | Rappel, intervalle à 95 % | Vidéos sans chute touchées, intervalle à 95 % | Précision | F1 |\n|---|---|---|---|---|")
    for s, m in r['seuils'].items():
        print(f"| {s} | {m['rappel'][0]:.1%} [{m['ic_rappel'][0]:.1%} ; {m['ic_rappel'][1]:.1%}] | {m['videos_fausse_alarme'][0] / max(m['videos_sans_chute'], 1):.1%} "
              f"[{m['ic_touchees'][0]:.1%} ; {m['ic_touchees'][1]:.1%}] | {m['precision'][0]:.1%} | {m['f1'][0]:.2f} |")
    print('\nMatrice de confusion (moyenne des graines ; lignes = réel)\n| |' + ' | '.join(CLASSES) + ' |\n|' + '---|' * 7)
    for c, l in zip(CLASSES, r['confusion']): print(f'| {c} | ' + ' | '.join(map(str, l)) + ' |')
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f: json.dump(r, f, indent=1, ensure_ascii=False)


if __name__ == '__main__':
    main()
