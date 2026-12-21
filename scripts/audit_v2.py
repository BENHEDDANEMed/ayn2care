"""Audit des données avant la V2 (docs/AUDIT_V2.md). Depuis ayn2care/ :
    python scripts/audit_v2.py                 # prétraitement, étiquettes, doublons, scènes, découpage A7, vitesse de descente
    python scripts/audit_v2.py pieces          # + fonds des vidéos (demande data/processed/videos_test/videos, livrable 1)
    python scripts/audit_v2.py pose V1 V2 ...  # + couverture du squelette, réglage de A4 contre celui de l'application (demande yolo26n-pose.pt)
Entrées : data/processed/{skeletons/, events.csv, oof_seeds_nano_vit.npz}, data/annotations/annotations.csv."""
import csv, glob, hashlib, os, re, sys
from collections import Counter, defaultdict
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.preprocess.windows import WIN_S, make_windows

CL = ['chute', 'au_sol_apres_chute', 's_asseoir', 'se_pencher_ramasser', 's_allonger_volontaire', 'autre']
P = 'data/processed'
scene = lambda v: re.search(r'le2i_(.+?)_video', v).group(1) if v.startswith('le2i') else 'ur'


def classe_video(v, ann):
    """Étiquette d'une vidéo sans chute, avec la même clé que A4b (scène et nom d'origine)."""
    if v.startswith('le2i'):
        m = re.match(r'le2i_(.+?)_video_(\d+)_$', v); return ann.get(('le2i', m.group(1), f'video ({m.group(2)})'))
    m = re.search(r'rgb_(adl|fall)_(\d+)_cam0', v); return ann.get(('ur_fall', 'ur', f'{m.group(1)}-{m.group(2)}-cam0-rgb'))


def label_fall(c, half, s, e):     # copie de A4b, cellule 2
    ov = max(0, min(c + half, e) - max(c - half, s))
    return 'chute' if ov >= .5 * max(1, e - s) else ('au_sol_apres_chute' if c > e else 'autre')


def pretraitement(S, z):
    """Refait fenêtres et étiquettes avec src/preprocess/windows.py et les compare à la sortie Kaggle (oof)."""
    ev = {r['video_id']: (int(r['start']), int(r['end'])) for r in csv.DictReader(open(f'{P}/events.csv', encoding='utf-8'))}
    ann = {(r['source'], r['scene'], r['name']): r['classe'] for r in csv.DictReader(open('data/annotations/annotations.csv', encoding='utf-8'))}
    R = {}
    for v, d in S.items():
        rng = ev.get(v); cls = None if rng else classe_video(v, ann); fps0 = 25 if v.startswith('le2i') else 30
        if rng is None and cls in (None, 'ignorer'): continue
        for _, _, c in make_windows(d['sk'], float(d['fps'])):
            c0 = int(d['idx'][min(c, len(d['idx']) - 1)]); R[(v, c0)] = CL.index(label_fall(c0, WIN_S * fps0 / 2, *rng) if rng else cls)
    K = {(a, int(b)): int(c) for a, b, c in zip(z['group'].astype(str), z['cf'], z['y'])}
    print(f"1. Prétraitement : {len(K)} fenêtres Kaggle, {len(R)} refaites ici, {len(K.keys() & R.keys())} communes, "
          f"{sum(K[k] != R[k] for k in K.keys() & R.keys())} étiquettes différentes")


def donnees(S, z):
    g, y, cf = z['group'].astype(str), z['y'], z['cf']
    h = defaultdict(list)
    for v, d in S.items(): h[hashlib.sha256(np.nan_to_num(d['sk'], nan=-1).round(1).tobytes()).hexdigest()].append(v)
    paires = [sorted(c) for c in h.values() if len(c) > 1]; print('2. Doublons (squelettes identiques) :', paires)
    vc = {v: 'chute' if (y[g == v] == 0).any() else CL[Counter(y[g == v]).most_common(1)[0][0]] for v in set(g)}
    t = defaultdict(Counter)
    for v, c in vc.items(): t[scene(v)][c] += 1
    print('3. Vidéos par scène et par classe :'); [print(f'   {s} : {dict(t[s])}') for s in sorted(t)]
    from sklearn.model_selection import GroupShuffleSplit
    a, _ = next(GroupShuffleSplit(1, test_size=.15, random_state=0).split(np.arange(len(y)), groups=g)); tr = set(g[a])
    print('4. Découpage A7 (15 % de validation, random_state=0) : paires coupées en deux :', [p for p in paires if (p[0] in tr) != (p[1] in tr)])
    from sklearn.metrics import roc_auc_score
    def vit(v, c):     # plus forte descente du bassin sur la fenêtre, en longueurs de tronc par seconde
        d = S[v]; i = np.searchsorted(d['idx'], c); sl = slice(max(0, i - 19), i + 19)
        with np.errstate(all='ignore'):
            hp, sh = np.nanmean(d['sk'][sl][:, [11, 12], 1], 1), np.nanmean(d['sk'][sl][:, [5, 6], 1], 1); tor = np.nanmedian(np.abs(hp - sh)); dv = np.diff(hp) * float(d['fps']) / tor
        return np.nanmax(dv) if np.isfinite(dv).any() and tor > 5 else np.nan
    m = np.isin(y, [0, 4]); f = np.array([vit(v, c) for v, c in zip(g[m], cf[m])]); yy, gg = (y[m] == 0).astype(int), g[m]; ok = np.isfinite(f)
    f, yy, gg = f[ok], yy[ok], gg[ok]; U = np.unique(gg); r = np.random.default_rng(0); bs = []
    for _ in range(1000):
        s = np.concatenate([np.where(gg == u)[0] for u in r.choice(U, len(U))])
        if len(set(yy[s])) == 2: bs.append(roc_auc_score(yy[s], f[s]))
    print(f'5. Vitesse de descente du bassin, chute contre s\'allonger : AUC {roc_auc_score(yy, f):.2f} [{np.percentile(bs, 2.5):.2f} ; {np.percentile(bs, 97.5):.2f}], {len(f)} fenêtres, tirage par vidéo')
    print('6. Pas réels : ' + ' ; '.join(f'{s} {int(round(3 * q))} images = {int(round(3 * q)) / q:.2f} s, pas {int(round(.5 * q))} = {int(round(.5 * q)) / q:.3f} s' for s, q in (('Le2i', 12.5), ('UR Fall', 15.0))))


def pieces():
    """Fond médian de chaque vidéo (10 images, 40 × 30 en gris) ; corrélation entre groupes de vidéos."""
    import imageio.v3 as iio, cv2
    F = {}
    for p in sorted(glob.glob(f'{P}/videos_test/videos/*.mp4')):
        fr = iio.imread(p); m = np.median(fr[np.linspace(0, len(fr) - 1, 10).astype(int)], 0).astype(np.uint8)
        F[os.path.basename(p)[:-4]] = cv2.resize(cv2.cvtColor(m, cv2.COLOR_RGB2GRAY), (40, 30)).astype(float).ravel()
    vs = list(F); X = np.stack([F[v] for v in vs]); X = (X - X.mean(1, keepdims=True)) / X.std(1, keepdims=True); C = X @ X.T / X.shape[1]
    L = np.array([scene(v) if v.startswith('le2i') else ('ur_chute' if '_rgb_fall_' in v else 'ur_activite') for v in vs])
    print('7. Fonds des vidéos, corrélation médiane (1 = même image) :')
    for a, b in (('Coffee_room_01', 'Coffee_room_02'), ('Home_01', 'Home_02'), ('ur_chute', 'ur_activite'), ('Coffee_room_01', 'Home_01')):
        print(f'   {a} / {b} : {np.median(C[np.ix_(L == a, L == b)]):.2f} (dans {a} : {np.median(C[np.ix_(L == a, L == a)]):.2f}, dans {b} : {np.median(C[np.ix_(L == b, L == b)]):.2f})')


def pose(videos):
    """A4 appelait track() sans `conf` (Ultralytics met alors 0,1) ; PoseTracker passe conf=0,25. Même vidéo, deux réglages."""
    from src.preprocess.pose import PoseTracker, extract_video
    print('8. Images où le bassin est vu (squelette de la personne principale) :')
    for c in (None, .25):
        tr = PoseTracker(weights='yolo26n-pose.pt', conf=c); res = []
        for v in videos:
            r = extract_video(f'{P}/videos_test/videos/{v}.mp4', tr, src_fps=25 if v.startswith('le2i') else 30); a = np.isfinite(r['sk'][:, 11, 0])
            b = np.isfinite(np.load(f'{P}/skeletons/{v}.npz')['sk'][:, 11, 0]); n = min(len(a), len(b)); res.append((a.mean(), b.mean(), (a[:n] == b[:n]).mean()))
        print(f"   conf={'0,1 (A4)' if c is None else '0,25 (appli)'} : {np.mean([x[0] for x in res]):.3f} ; squelettes d'entraînement : {np.mean([x[1] for x in res]):.3f} ; images en accord : {np.mean([x[2] for x in res]):.3f}")


if __name__ == '__main__':
    S = {os.path.basename(f)[:-4]: np.load(f) for f in sorted(glob.glob(f'{P}/skeletons/*.npz'))}; z = np.load(f'{P}/oof_seeds_nano_vit.npz')
    pretraitement(S, z); donnees(S, z)
    if 'pieces' in sys.argv: pieces()
    if 'pose' in sys.argv: pose(sys.argv[sys.argv.index('pose') + 1:])
