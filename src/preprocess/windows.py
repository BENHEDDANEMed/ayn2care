"""Prétraitement des squelettes -> fenêtres normalisées (T=32, 17, 3), IDENTIQUE à A4b (fonctions copiées du notebook).
Entrée : sk (T, 17, 3) en pixels (x, y, confiance ; NaN si personne absente) à la cadence `fps` (images/s du squelette, ex. 15).
Sortie : fenêtres de 3 s tous les 0,5 s : (indice de début, X (32,17,3), indice du centre)."""
import warnings, numpy as np
warnings.filterwarnings('ignore', message='Mean of empty slice', category=RuntimeWarning)   # images sans personne : normal
T_OUT, WIN_S, STRIDE_S = 32, 3.0, 0.5
MIN_PRESENT, MIN_CONF, MAX_GAP_S = 0.5, 0.3, 1.0

def clean(sk, fps):
    """Points peu fiables -> NaN ; trous <= MAX_GAP_S interpolés ; renvoie (xy, conf)."""
    xy = sk[..., :2].astype(np.float32).copy(); cf = np.nan_to_num(sk[..., 2])
    xy[cf < MIN_CONF] = np.nan
    gap = int(MAX_GAP_S * fps)
    for j in range(17):
        for c in range(2):
            v = xy[:, j, c]; miss = ~np.isfinite(v); i = 0
            while i < len(v):
                if miss[i]:
                    k = i
                    while k < len(v) and miss[k]: k += 1
                    if i > 0 and k < len(v) and (k - i) <= gap:
                        v[i:k] = np.interp(np.arange(i, k), [i - 1, k], [v[i - 1], v[k]])
                    i = k
                else: i += 1
    conf = np.where(np.isfinite(xy[..., 0]), np.maximum(cf, MIN_CONF), 0).astype(np.float32)
    return xy, conf

def body(xy):
    sh = np.nanmean(xy[:, [5, 6], :], axis=1); hp = np.nanmean(xy[:, [11, 12], :], axis=1)
    return sh, hp, np.linalg.norm(sh - hp, axis=1)

def windows(xy, conf, fps):
    """Génère (début, X (32,17,3), indice du centre) pour chaque fenêtre valide."""
    W = int(round(WIN_S * fps)); S = max(1, int(round(STRIDE_S * fps)))
    sh, hp, torso = body(xy); present = np.isfinite(xy[..., 0]).sum(1) >= 8
    sel = np.linspace(0, W - 1, T_OUT).round().astype(int)
    for a in range(0, len(xy) - W + 1, S):
        sl = slice(a, a + W)
        if present[sl].mean() < MIN_PRESENT: continue
        s = np.nanmedian(torso[sl]); h = hp[sl]; ok = np.isfinite(h[:, 0])
        if not np.isfinite(s) or s < 5 or not ok.any(): continue
        x = np.nan_to_num((xy[sl][sel] - h[ok][0]) / s)
        yield a, np.concatenate([x, conf[sl][sel][..., None]], -1).astype(np.float32), a + W // 2


def make_windows(sk, fps):
    """Squelettes bruts (T,17,3) -> générateur de (début, X, centre), comme dans A4b."""
    xy, conf = clean(np.asarray(sk, np.float32), fps)
    return windows(xy, conf, fps)
