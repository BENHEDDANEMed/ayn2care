"""Étude des réglages d'AYN² Care : chaque essai est enregistré (courbes, scores, prédictions), y compris les échecs.

Protocole imbriqué. Pour noter la scène A, on choisit les réglages SANS la regarder :
- un modèle est entraîné sans deux scènes {A, B}, puis prédit A et B ;
- les prédictions de B servent à choisir les réglages quand A est notée, et inversement (10 paires pour 5 scènes) ;
- les réglages choisis sont ensuite réentraînés sans A seule, avec plusieurs graines : ce sont les scores à publier.
Règle de choix fixée avant de lancer : AP (aire précision-rappel) « chute contre le reste », sur les scènes intérieures réunies.
"""
import csv, glob, itertools, json, os, re, shutil, time
import numpy as np, torch, torch.nn as nn
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

DEV = 'cuda' if torch.cuda.is_available() else 'cpu'
SWAP = [0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15]      # gauche <-> droite (COCO)

# Référence = réglages d'A6b_vitesse. Chaque variante ne change qu'UNE chose.
BASE = dict(archi='gru', h=128, couches=2, resume='moyenne', vitesse=True, confiance=True, lr=1e-3, lot=64, dropout=.3, wd=1e-2,
            epoques=40, choix='f1', classes=6, poids='racine', augment=True)
VARIANTES = {'archi': ['lstm', 'transformer', 'tcn', 'logistique'], 'h': [32, 64, 256], 'couches': [1, 3], 'resume': ['max', 'attention'],
             'vitesse': [False], 'confiance': [False], 'lr': [3e-4, 3e-3], 'lot': [32, 128], 'dropout': [0., .5], 'wd': [0., 1e-1],
             'choix': ['ap', 'derniere'], 'classes': [2], 'poids': ['aucun', 'inverse'], 'augment': [False]}
CONFIGS = [dict(BASE)] + [dict(BASE, **{k: v}) for k, vs in VARIANTES.items() for v in vs]
# 80 époques : seulement pour voir si 40 suffisent (courbes)
CONFIGS.append(dict(BASE, epoques=80))
nom = lambda c: ','.join(f'{k}={v}' for k, v in c.items() if BASE[k] != v) or 'reference'


def entrees(x, c):
    """(B, 32, 17, 3) -> (B, 32, F) : position, confiance, vitesse (nulle si un des deux points est absent)."""
    xy, cf = x[..., :2], x[..., 2:]; parts = [xy]
    if c['confiance']: parts.append(cf)
    if c['vitesse']:
        v = (xy[:, 1:] - xy[:, :-1]) * ((cf[:, 1:] > 0) & (cf[:, :-1] > 0)).float() * 10
        parts.append(torch.cat([torch.zeros_like(v[:, :1]), v], 1))
    return torch.cat(parts, -1).flatten(2)


class Reseau(nn.Module):
    def __init__(s, c, n):
        super().__init__(); s.c = c; f = 17 * (2 + c['confiance'] + 2 * c['vitesse']); h, k = c['h'], c['couches']; d = 2 * h
        if c['archi'] in ('gru', 'lstm'):
            s.corps = (nn.GRU if c['archi'] == 'gru' else nn.LSTM)(f, h, k, batch_first=True, dropout=.2 if k > 1 else 0, bidirectional=True)
        elif c['archi'] == 'transformer':
            d = 64; s.emb = nn.Linear(f, d); s.pos = nn.Parameter(torch.zeros(1, 32, d))
            s.corps = nn.TransformerEncoder(nn.TransformerEncoderLayer(d, 4, 128, .1, batch_first=True), k, enable_nested_tensor=False)
        elif c['archi'] == 'tcn':
            d = h; s.corps = nn.Sequential(*[m for i in range(k + 1) for m in (nn.Conv1d(f if i == 0 else h, h, 3, padding=2 ** i, dilation=2 ** i), nn.BatchNorm1d(h), nn.ReLU(), nn.Dropout(.2))])
        else: d = 32 * f                                                       # régression logistique : aucune couche cachée
        s.att = nn.Linear(d, 1) if c['resume'] == 'attention' else None; s.fc = nn.Sequential(nn.Dropout(c['dropout']), nn.Linear(d, n))

    def forward(s, x):
        x = entrees(x, s.c); a = s.c['archi']
        if a == 'logistique': return s.fc(x.flatten(1))
        z = s.corps(x)[0] if a in ('gru', 'lstm') else s.corps(s.emb(x) + s.pos) if a == 'transformer' else s.corps(x.transpose(1, 2)).transpose(1, 2)
        z = z.max(1)[0] if s.c['resume'] == 'max' else (z * s.att(z).softmax(1)).sum(1) if s.att is not None else z.mean(1)
        return s.fc(z)


def augmenter(x):
    """Entraînement seulement : miroir, échelle ± 10 %, bruit léger (identique à A6b_vitesse)."""
    B, dv = len(x), x.device; m = x.clone(); m[..., 0] = -m[..., 0]; m = m[:, :, SWAP]
    x = torch.where((torch.rand(B, device=dv) < .5)[:, None, None, None], m, x).clone()
    x[..., :2] *= 1 + .1 * (torch.rand(B, 1, 1, 1, device=dv) * 2 - 1)
    x[..., :2] += .02 * torch.randn_like(x[..., :2]) * (x[..., 2:] > 0); return x


def predire(m, x):
    m.eval()
    with torch.no_grad(): return torch.cat([m(b).softmax(-1) for b in x.split(512)]).cpu().numpy()


def decoupe(idx, y, group, graine=0):
    """20 % des VIDÉOS en validation, en gardant la même part de vidéos de chute."""
    r = np.random.default_rng(graine); va = []
    vs = np.unique(group[idx]); chute = np.array([(y[idx][group[idx] == v] == 0).any() for v in vs])
    for sel in (vs[chute], vs[~chute]): va += list(r.permutation(sel)[:max(1, round(.2 * len(sel)))] if len(sel) else [])
    m = np.isin(group[idx], va); return idx[~m], idx[m]


def entrainer(c, graine, tr, va, X, y):
    """-> (modèle à l'époque choisie, époque, courbes). `choix` : f1 (macro), ap (chute contre le reste) ou derniere."""
    torch.manual_seed(graine); np.random.seed(graine); n = c['classes']; cible = y if n == 6 else (y != 0).astype(int)
    m = Reseau(c, n).to(DEV); cpt = np.maximum(np.bincount(cible[tr], minlength=n), 1)
    w = {'racine': (cpt.sum() / (n * cpt)) ** .5, 'inverse': cpt.sum() / (n * cpt), 'aucun': np.ones(n)}[c['poids']]
    perte = nn.CrossEntropyLoss(weight=torch.tensor(w, dtype=torch.float32, device=DEV))
    opt = torch.optim.AdamW(m.parameters(), c['lr'], weight_decay=c['wd']); sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, c['epoques'])
    Xt, t, Xv, tv = X[tr], torch.as_tensor(cible[tr], device=DEV), X[va], torch.as_tensor(cible[va], device=DEV)
    mieux, etat, choisie, courbes = -1, None, 0, []
    for ep in range(1, c['epoques'] + 1):
        m.train(); total = 0.
        for b in torch.randperm(len(t), device=DEV).split(c['lot']):
            if len(b) < 2: continue                                            # BatchNorm (tcn) a besoin de deux exemples
            opt.zero_grad(); l = perte(m(augmenter(Xt[b]) if c['augment'] else Xt[b]), t[b]); l.backward(); opt.step(); total += l.item() * len(b)
        sched.step(); p = predire(m, Xv)
        with torch.no_grad(): lv = perte(torch.log(torch.as_tensor(p, device=DEV) + 1e-9), tv).item()
        f1, ap = f1_score(cible[va], p.argmax(1), average='macro', zero_division=0), average_precision_score(y[va] == 0, p[:, 0])
        courbes.append((ep, total / len(t), lv, f1, ap)); s = {'f1': f1, 'ap': ap, 'derniere': ep}[c['choix']]
        if s > mieux: mieux, choisie, etat = s, ep, {k: v.detach().clone() for k, v in m.state_dict().items()}
    m.load_state_dict(etat); return m, choisie, courbes


def lancer(donnees, sortie, configs=CONFIGS, graines=(0,), etape='selection', limite_h=8.0, scenes=None):
    """etape='selection' : 10 paires de scènes ; etape='finale' : une scène laissée de côté. Reprend où la session s'est arrêtée."""
    d = np.load(donnees); y, group, scene = d['y'].astype(int), d['group'].astype(str), d['scene'].astype(str); X = torch.as_tensor(d['X'], device=DEV)
    S = sorted(set(scene)); retraits = list(itertools.combinations(S, 2)) if etape == 'selection' else [(s,) for s in scenes or S]
    os.makedirs(f'{sortie}/essais', exist_ok=True); t0 = time.time(); plan = [(r, g, c) for c in configs for g in graines for r in retraits]
    for k, (retrait, g, c) in enumerate(plan, 1):
        cle = re.sub(r'[^A-Za-z0-9_.-]', '-', f"{etape}__{nom(c)}__{'+'.join(retrait)}__g{g}"); f = f'{sortie}/essais/{cle}.npz'
        if os.path.exists(f): continue
        if (time.time() - t0) / 3600 > limite_h: print('Limite de temps : relancer le carnet pour continuer.'); return False
        te = np.where(np.isin(scene, retrait))[0]; tr, va = decoupe(np.where(~np.isin(scene, retrait))[0], y, group)
        assert not (set(group[tr]) | set(group[va])) & set(group[te]) and not set(group[tr]) & set(group[va])
        t1 = time.time(); m, ep, co = entrainer(c, g, tr, va, X, y); p = predire(m, X[te]).astype(np.float32)
        np.savez_compressed(f'{sortie}/en_cours.npz', P=p, te=te, epoque=ep, courbes=np.array(co), config=json.dumps(c), nom=nom(c), retrait=retrait, graine=g,
                            parametres=sum(q.numel() for q in m.parameters()), secondes=time.time() - t1); os.replace(f'{sortie}/en_cours.npz', f)
        print(f'{k}/{len(plan)} {cle} | époque {ep} | AP retrait {average_precision_score(y[te] == 0, p[:, 0]):.3f} | {time.time() - t1:.0f} s', flush=True)
    return True


def lire(sortie, etape):
    out = []
    for f in sorted(glob.glob(f'{sortie}/essais/{etape}__*.npz')):
        with np.load(f) as z: out.append({k: z[k] for k in z.files})
    return out


def ecrire(chemin, lignes):
    with open(chemin, 'w', newline='', encoding='utf-8') as f: w = csv.DictWriter(f, lignes[0].keys()); w.writeheader(); w.writerows(lignes)


def tableau(donnees, sortie):
    """Une ligne par réglage et par scène à noter. `ap_choix` ne contient aucune prédiction de cette scène, ni d'un modèle qui l'a vue."""
    d = np.load(donnees); y, scene = d['y'].astype(int), d['scene'].astype(str); essais = lire(sortie, 'selection'); lignes = []
    for n in sorted({str(e['nom']) for e in essais}):
        mes = [e for e in essais if str(e['nom']) == n]
        for A in sorted(set(scene)):
            ap, ep = [], []
            for g in sorted({int(e['graine']) for e in mes}):
                ici = [e for e in mes if int(e['graine']) == g and A in e['retrait']]
                P = np.concatenate([e['P'][scene[e['te']] != A, 0] for e in ici]); Y = np.concatenate([y[e['te']][scene[e['te']] != A] == 0 for e in ici])
                ap.append(average_precision_score(Y, P)); ep += [int(e['epoque']) for e in ici]
            lignes.append(dict(reglage=n, scene_notee=A, ap_choix=round(float(np.mean(ap)), 4), ecart_graines=round(float(np.std(ap, ddof=1)), 4) if len(ap) > 1 else '',
                               graines=len(ap), epoque_mediane=float(np.median(ep)), parametres=int(mes[0]['parametres'])))
    ecrire(f'{sortie}/tableau_selection.csv', lignes); return lignes


def choisir(lignes):
    """Règle fixée à l'avance : pour chaque réglage, la meilleure valeur remplace la référence si elle gagne plus que le bruit entre graines
    de la référence ; les changements retenus sont ensuite réunis. -> {scène: {'reference', 'choisi'}}"""
    out = {}
    for A in sorted({l['scene_notee'] for l in lignes}):
        ap = {l['reglage']: l['ap_choix'] for l in lignes if l['scene_notee'] == A}
        bruit = next(l['ecart_graines'] for l in lignes if l['scene_notee'] == A and l['reglage'] == 'reference') or 0.
        c = dict(BASE)
        for k, vs in VARIANTES.items():
            v = max(vs, key=lambda v: ap.get(nom(dict(BASE, **{k: v})), -1))
            if ap.get(nom(dict(BASE, **{k: v})), -1) > ap['reference'] + bruit: c[k] = v
        out[A] = dict(reference=dict(BASE), choisi=c)
    return out


def finale(donnees, sortie, choix, graines=(0, 1, 2), limite_h=8.0):
    """Réentraîne sans la scène notée la référence et le réglage choisi pour elle."""
    t0 = time.time()
    return all(lancer(donnees, sortie, [c], graines, 'finale', limite_h - (time.time() - t0) / 3600, [A]) for A, cs in choix.items() for c in ([cs['reference']] if cs['choisi'] == cs['reference'] else cs.values()))


def assembler(donnees, sortie, choix):
    """Prédictions hors-pli au format de evaluate.py : oof_reference.npz et oof_choisi.npz (clé GRU : graines x N x 6)."""
    d = np.load(donnees); N = len(d['y']); essais = lire(sortie, 'finale'); G = sorted({int(e['graine']) for e in essais}); out = {}
    for v in ('reference', 'choisi'):
        P = np.full((len(G), N, 6), np.nan, np.float32)
        for A, cs in choix.items():
            for e in essais:
                if A in e['retrait'] and json.loads(str(e['config'])) == cs[v]:
                    p = e['P']; P[G.index(int(e['graine'])), e['te']] = p if p.shape[1] == 6 else np.c_[p[:, 0], np.zeros((len(p), 4)), p[:, 1]]
        assert np.isfinite(P).all(), f'{v} : prédictions manquantes'
        np.savez_compressed(f'{sortie}/oof_{v}.npz', GRU=P, y=d['y'], group=d['group'], cf=d['cf']); out[v] = [average_precision_score(d['y'] == 0, p[:, 0]) for p in P]
    return out


def figures(sortie):
    """Courbes d'apprentissage : moyenne des essais de sélection, bande = écart-type ; trait pointillé = époque choisie (médiane)."""
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    essais = lire(sortie, 'selection'); os.makedirs(f'{sortie}/figures', exist_ok=True)
    for n in sorted({str(e['nom']) for e in essais}):
        mes = [e for e in essais if str(e['nom']) == n]; C = np.stack([e['courbes'] for e in mes]); x = C[0, :, 0]; fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
        for a, k, nom_, coul in ((0, 1, 'entraînement', '#1f6f54'), (0, 2, 'validation', '#d9822b'), (1, 3, 'F1 macro, validation', '#1f6f54'), (1, 4, 'AP chute, validation', '#d9822b')):
            m, e = C[:, :, k].mean(0), C[:, :, k].std(0); ax[a].plot(x, m, color=coul, label=nom_); ax[a].fill_between(x, m - e, m + e, color=coul, alpha=.18, lw=0)
        for a, t in zip(ax, ('Perte', 'Score')): a.axvline(np.median([e['epoque'] for e in mes]), color='#555', ls=':', label='époque choisie'); a.set(xlabel='Époque', title=t); a.legend(frameon=False, fontsize=8); a.spines[['top', 'right']].set_visible(False)
        fig.suptitle(f'{n} ({len(mes)} essais)'); fig.tight_layout(); fig.savefig(f"{sortie}/figures/{re.sub(r'[^A-Za-z0-9_.-]', '-', n)}.png", dpi=150); plt.close(fig)


def influence(tableau_csv, image):
    """Un réglage par ligne : écart d'AP avec la référence, moyenne des 5 scènes (point) et étendue (trait). Bande grise = bruit entre graines."""
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    with open(tableau_csv, encoding='utf-8') as f: L = list(csv.DictReader(f))
    ref = {l['scene_notee']: float(l['ap_choix']) for l in L if l['reglage'] == 'reference'}; bruit = np.mean([float(l['ecart_graines']) for l in L if l['reglage'] == 'reference'])
    d = {n: [float(l['ap_choix']) - ref[l['scene_notee']] for l in L if l['reglage'] == n] for n in {l['reglage'] for l in L} - {'reference'}}; ordre = sorted(d, key=lambda n: np.mean(d[n]))
    plt.rcParams.update({'font.size': 10, 'text.color': '#1b2420', 'axes.labelcolor': '#4b554f', 'xtick.color': '#4b554f', 'ytick.color': '#1b2420'})
    fig, ax = plt.subplots(figsize=(8, 8.2)); ax.axvspan(-bruit, bruit, color='#e6e8e4', lw=0); ax.axvline(0, color='#8a938d', lw=1)
    for i, n in enumerate(ordre): ax.plot([min(d[n]), max(d[n])], [i, i], color='#9cc4b3', lw=2, solid_capstyle='round'); ax.plot(np.mean(d[n]), i, 'o', ms=8, color='#1f6f54', mec='white', mew=1.5)
    ax.set_yticks(range(len(ordre)), [n.replace('=', ' = ') for n in ordre]); ax.tick_params(length=0); ax.spines[['top', 'right', 'left']].set_visible(False); ax.grid(axis='x', color='#eceeea', lw=.8); ax.set_axisbelow(True); ax.set_ylim(-.8, len(ordre) - .2)
    ax.set_xlabel("Écart d'AP avec la référence (à droite : mieux)"); ax.set_title("Aucun réglage n'est meilleur dans toutes les scènes", loc='left', fontweight='bold', pad=26)
    ax.text(0, 1.012, 'Point : moyenne des 5 scènes. Trait : de la pire à la meilleure scène. Bande grise : bruit entre graines.', transform=ax.transAxes, color='#4b554f', fontsize=9); fig.tight_layout(); fig.savefig(image, dpi=150); plt.close(fig)


def reprendre(sortie, entree='/kaggle/input'):
    """Copie les essais déjà faits lors d'une session précédente (sortie du carnet ajoutée en Input)."""
    os.makedirs(f'{sortie}/essais', exist_ok=True); n = 0
    for f in glob.glob(f'{entree}/**/essais/*.npz', recursive=True):
        c = f'{sortie}/essais/{os.path.basename(f)}'
        if not os.path.exists(c): shutil.copy(f, c); n += 1
    return n
