"""Tableau de comparaison honnête : règle simple, régression logistique, GRU, Transformer, second regard, avec intervalles à 95 %.
Usage : python scripts/statistiques.py

Règles fixées avant de lancer : mêmes fenêtres, mêmes scènes laissées de côté et mêmes règles que B1 ; seuil 0,5 pour tous les modèles appris ;
aucun réglage des modèles simples (régression logistique C = 0,1) ; le seuil de la règle simple est choisi sur les autres scènes (F1 par événement).
L'unité est la VIDÉO : on tire les vidéos au hasard avec remise. Une différence est « établie » si son intervalle ne contient pas 0."""
import pathlib, sys, warnings
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R)); sys.path.insert(0, str(R / 'scripts'))
from compare_decision import charger_squelettes, decisions
from src.decision.decider import Reglages, signaux
from src.evaluation.evaluate import charger, evaluer, intervalle, lire_chutes, par_video, scene
from src.preprocess.windows import WIN_S, make_windows

D = R / 'data' / 'processed'


def mesures(X):
    """Fenêtre -> grandeurs qu'on peut expliquer : hauteurs, vitesses de descente, angle du tronc, largeur/hauteur du corps. NaN si invisible."""
    xy = np.where(X[..., 2:] > 0, X[..., :2], np.nan); dt = WIN_S / (X.shape[1] - 1); m = lambda j: np.nanmean(xy[:, :, j], 2)
    tete, ep, ha, ch = m([0, 1, 2, 3, 4]), m([5, 6]), m([11, 12]), m([15, 16]); out = []
    boite = np.nanmax(xy, 2) - np.nanmin(xy, 2); angle = np.degrees(np.arctan2(abs(ep[..., 0] - ha[..., 0]), ha[..., 1] - ep[..., 1]))
    for s in (ha[..., 1], ep[..., 1], tete[..., 1] - ha[..., 1], ch[..., 1] - ha[..., 1], angle, boite[..., 0] / (boite[..., 1] + .1)):
        d, f = np.nanmean(s[:, :8], 1), np.nanmean(s[:, -8:], 1); out += [np.nanmax(s, 1), np.nanmin(s, 1), d, f, f - d]
        for k in (3, 6): v = (s[:, k:] - s[:, :-k]) / (k * dt); out += [np.nanmax(v, 1), np.nanmin(v, 1)]
    out.append(np.nanmax(abs(ha[:, 3:, 0] - ha[:, :-3, 0]) / (3 * dt), 1)); return np.clip(np.stack(out, 1), -50, 200)


VITESSE_BASSIN = 7      # colonne : descente la plus rapide du bassin (6 images, environ 0,6 s), en troncs par seconde


def main():
    warnings.filterwarnings('ignore'); PG, y, g, t = charger(D / 'oof_seeds_nano_vit.npz', 'GRU'); PT = charger(D / 'oof_seeds_nano_vit.npz', 'Transformer')[0]
    ch = lire_chutes(D / 'events.csv'); sks = charger_squelettes(D / 'skeletons', set(g) | set(ch)); sc = np.array([scene(v) for v in g]); X = np.zeros((len(y), 32, 17, 3), np.float32)
    for v in dict.fromkeys(g):
        W = [w[1] for w in make_windows(*sks[v][:2])]; i = np.where(g == v)[0]; assert len(W) == len(i), v; X[i] = W
    Z = mesures(X); chute = (y == 0).astype(int); six = lambda p: np.concatenate([p[:, None], np.zeros((len(p), 5))], 1)[None]; lr, regle = np.zeros(len(y)), np.zeros(len(y))
    for s in sorted(set(sc)):
        a = sc != s; m = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=.1, max_iter=3000, class_weight='balanced')).fit(Z[a], chute[a]); lr[~a] = m.predict_proba(Z[~a])[:, 1]
        v = np.nan_to_num(Z[:, VITESSE_BASSIN]); autres = {w: c for w, c in ch.items() if scene(w) != s}
        regle[~a] = (v >= max(np.quantile(v[a], np.linspace(.5, .99, 50)), key=lambda q: evaluer(six((v[a] >= q).astype(float))[0], y[a], g[a], t[a], autres, .5)['f1']))[~a]
    sig = {v: signaux(sk, fps, Reglages()) for v, (sk, fps, _) in sks.items()}; deux = lambda P: [decisions(p, g, t, sks, Reglages(), sig) for p in P]
    V = {'Règle : vitesse du bassin': (six(regle), None, .5), 'Régression logistique': (six(lr), None, .5), 'GRU (retenu)': (PG, None, .5), 'GRU, seuil 0,99': (PG, None, .99), 'Transformer': (PT, None, .5),
         'Régression logistique + second regard': (six(lr), 1, .5), 'GRU + second regard (application)': (PG, 1, .5), 'Transformer + second regard': (PT, 1, .5)}; B, ic = {}, lambda q: '[{:.1%} ; {:.1%}]'.format(*q)
    print('| Variante | Rappel [95 %] | Vidéos sans chute touchées [95 %] | Précision | F1 | Rappel sur les 126 chutes |\n|---|---|---|---|---|---|')
    for n, (P, d, s) in V.items():
        B[n] = b = par_video(P, y, g, t, ch, s, deux(P) if d else None); de, fa = b['detectee'].sum(1), b['fausses'].sum(1); nd = len(b['chutes'])
        print(f"| {n} | {b['detectee'].mean():.1%} {ic(intervalle(b['detectee']))} | {b['touchee'].sum(1).mean():.1f}/{len(b['sans_chute'])} = {b['touchee'].mean():.1%} {ic(intervalle(b['touchee']))} | "
              f"{np.mean(de / (de + fa)):.1%} | {np.mean(2 * de / (nd + de + fa)):.2f} | {de.mean() / 126:.1%} |")
    print('\nLes 8 chutes non datées d\'UR Fall n\'ont aucune fenêtre : toutes manquées, d\'où la dernière colonne.\n\n| Score par fenêtre | AUC, toutes | AUC Le2i | AUC UR Fall | AP |\n|---|---|---|---|---|'); u = sc == 'ur'
    for n, P in (('Vitesse du bassin', six(np.nan_to_num(Z[:, VITESSE_BASSIN]))), ('Régression logistique', six(lr)), ('GRU', PG), ('Transformer', PT)):
        q = np.mean([(roc_auc_score(chute, p[:, 0]), roc_auc_score(chute[~u], p[~u, 0]), roc_auc_score(chute[u], p[u, 0]), average_precision_score(chute, p[:, 0])) for p in P], 0); print(f'| {n} | ' + ' | '.join(f'{x:.3f}' for x in q) + ' |')
    print('\nDifférences sur les mêmes vidéos (seconde - première)\n| Première | Seconde | Rappel [95 %] | Vidéos touchées [95 %] |\n|---|---|---|---|')
    for a, b in (('Régression logistique', 'GRU (retenu)'), ('Régression logistique + second regard', 'GRU + second regard (application)'), ('GRU (retenu)', 'Transformer'), ('GRU (retenu)', 'GRU + second regard (application)'), ('GRU, seuil 0,99', 'GRU + second regard (application)')):
        q = []
        for k in ('detectee', 'touchee'): d = B[b][k].mean(0) - B[a][k].mean(0); i = intervalle(d[None]); q.append(f"{100 * d.mean():+.1f} points [{100 * i[0]:+.1f} ; {100 * i[1]:+.1f}]{'' if i[0] <= 0 <= i[1] else ' établie'}")
        print(f'| {a} | {b} | {q[0]} | {q[1]} |')


if __name__ == '__main__': main()
