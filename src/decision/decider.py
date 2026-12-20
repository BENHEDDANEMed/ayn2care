"""B2 : second regard. Le modèle (premier regard) signale une descente ; ici on juge l'issue sur le squelette brut :
la personne est-elle au sol, et se relève-t-elle ?

Trois déclencheurs :
1. P(chute) >= seuil          -> on observe `confirmation_s`, puis on annule SEULEMENT si la personne est visible, tronc droit ;
2. au sol et immobile longtemps sans alerte du modèle (glissade lente) -> confirmé ;
3. squelette perdu juste après une descente (corps caché ou mal détecté) -> confirmé, par prudence.

Pourquoi une preuve pour annuler : la première version annulait sur un simple doute (squelette perdu, descente peu visible)
et supprimait de vraies chutes sur les données réelles (docs/RESULTATS_B.md). Contrepartie : une personne qui s'allonge
volontairement déclenche une alerte si le modèle s'est alarmé, car rien ne distingue un lit du sol.

Pas de période muette : après une annulation, une nouvelle chute déclenche aussitôt. Après une confirmation,
une seule alerte tant que la personne ne s'est pas relevée. Tout est causal : rien n'utilise les images futures.

La « descente » est la baisse du bassin par rapport à sa position la plus haute des dernières secondes, en longueurs
de tronc (debout = 0, assise ou lit ~ 0,7, sol ~ 1,5). Limite : une personne qui s'approche de la caméra descend aussi dans l'image.
Les valeurs par défaut sont des HYPOTHÈSES, à régler avec scripts/compare_decision.py sur les données réelles.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Reglages:
    seuil: float = 0.5              # P(chute) qui ouvre un candidat
    confirmation_s: float = 1.5     # observation avant de décider
    descente_sol: float = 1.0       # à partir d'ici, la personne est au sol
    descente_doute: float = 0.5     # entre les deux : lit, siège, ou chute depuis une chaise
    angle_droit: float = 30.0       # tronc à moins de cet angle de la verticale = personne droite, seule preuve qui annule une alarme
    lente_s: float = 5.0            # durée au sol, immobile, pour une glissade lente (inf = désactivé)
    perdu_s: float = 2.0            # durée sans squelette après une descente (inf = désactivé)
    releve_s: float = 1.0           # durée debout pour clore une chute confirmée
    historique_s: float = 8.0       # recherche de la position haute de référence
    gel_s: float = 30.0             # tant que la personne est basse, la référence reste figée (durée maximale)


LISSAGE_S, MIN_CONF, AGE_MAX_S, BOUGE_MAX = 0.5, 0.3, 0.8, 0.1


def signaux(sk, fps, R):
    """Squelette brut -> par image : hauteur du bassin (pixels), référence haute, tronc, angle (degrés), immobile ; NaN si absents."""
    n = len(sk); xy = np.where(np.nan_to_num(sk[..., 2:]) >= MIN_CONF, sk[..., :2], np.nan).astype(float)
    milieu = lambda a, b: np.where(np.isnan(xy[:, a]), xy[:, b], np.where(np.isnan(xy[:, b]), xy[:, a], (xy[:, a] + xy[:, b]) / 2))
    hp, sh = milieu(11, 12), milieu(5, 6); ok = np.isfinite(hp[:, 0]) & np.isfinite(sh[:, 0]); tronc = np.linalg.norm(sh - hp, axis=1)
    k, h, u = max(1, round(LISSAGE_S * fps)), max(1, round(R.historique_s * fps)), max(2, round(fps))
    y, ref, tail, angle = np.full((4, n), np.nan); immobile = np.zeros(n, bool); fige = None      # fige = (référence, tronc, image du début)
    for i in range(n):
        r = np.arange(max(0, i - k + 1), i + 1); r = r[ok[r]]
        if len(r) < min(2, k): continue
        y[i] = np.median(hp[r, 1])
        if fige and (y[i] - fige[0]) / fige[1] >= R.descente_doute and (i - fige[2]) / fps <= R.gel_s: ref[i], tail[i] = fige[:2]
        else:
            g = np.arange(max(0, i - h + 1), i + 1); g = g[ok[g]]
            haut = g[hp[g, 1] <= np.percentile(hp[g, 1], 25)]; taille = np.median(tronc[haut])      # tronc mesuré en position haute, moins raccourci
            if taille < 5: y[i] = np.nan; continue
            ref[i], tail[i] = np.percentile(hp[g, 1], 10), taille; fige = (ref[i], taille, i)
        v = np.median(sh[r] - hp[r], axis=0); angle[i] = np.degrees(np.arctan2(abs(v[0]), -v[1]))
        s = np.arange(max(0, i - u + 1), i + 1); s = s[ok[s]]
        immobile[i] = len(s) >= u // 2 and max(np.ptp(hp[s], 0).max(), np.ptp(sh[s], 0).max()) < BOUGE_MAX * 2 * tail[i]
    return y, ref, tail, angle, immobile


def decider(probas, t_centre, t_dispo, sk, fps, size=None, reglages=Reglages(), sig=None):
    """-> liste d'événements {debut_s, fin_s, t_alerte_s, confiance, statut, raison}. `t_alerte_s` = instant de la décision.
    `sig` : résultat de `signaux` déjà calculé (réglage sur grille)."""
    R = reglages; n = len(sk)
    if not n: return []
    p = np.asarray(probas, float).reshape(-1, 6)[:, 0]; t_centre, t_dispo = np.asarray(t_centre, float), np.asarray(t_dispo, float)
    y, ref, tail, angle, immobile = signaux(np.asarray(sk), fps, R) if sig is None else sig; desc = (y - ref) / tail; vu = np.isfinite(desc)
    events, etat, c = [], 'calme', None; lent = debout = None; dernier = -1; repris = False; sol = None

    def evenement(i, debut, fin, conf, statut, raison):
        return dict(debut_s=round(float(debut), 2), fin_s=round(float(fin), 2), t_alerte_s=round(i / fps, 2), confiance=round(float(conf), 3), statut=statut, raison=raison)

    def juger(i, pmax, dmax):
        """Issue après observation -> (statut, raison)."""
        if not vu[i]: return 'confirme', 'squelette perdu après une descente' if dmax >= R.descente_doute else 'squelette perdu pendant l\'alarme'
        d = desc[i]
        if angle[i] < R.angle_droit: return 'annule', 'la personne s\'est relevée' if d < R.descente_doute and (dmax >= R.descente_doute or d < dmax / 2) else 'descente faible (assise ou penchée)'
        if d >= R.descente_sol: return 'confirme', 'au sol, immobile' if immobile[i] else 'au sol, ne se relève pas'
        return 'confirme', 'ne se redresse pas, hauteur incertaine'

    for i in range(n):
        t = i / fps; j = int(np.searchsorted(t_dispo, t + 1e-6, side='right')) - 1
        actif = j >= 0 and t - t_dispo[j] <= AGE_MAX_S and p[j] >= R.seuil
        if vu[i]: dernier = i
        if not actif: repris = False

        if etat == 'calme':
            sol = None
            if actif: etat, c = 'candidat', dict(i=i, j0=j, suite=repris)
            elif vu[i] and desc[i] >= R.descente_sol and immobile[i]:
                lent = i if lent is None else lent
                if (i - lent) / fps >= R.lente_s: events.append(evenement(i, lent / fps, t, 0, 'confirme', 'glissade lente : au sol et immobile')); etat, lent = 'au_sol', None
            elif vu[i]: lent = None
            elif dernier >= 0 and desc[dernier] >= R.descente_doute and (i - dernier) / fps >= R.perdu_s and not (events and events[-1]['statut'] == 'annule' and events[-1]['t_alerte_s'] >= dernier / fps):
                events.append(evenement(i, dernier / fps, t, 0, 'confirme', 'squelette perdu après une descente')); etat = 'au_sol'
        if etat == 'candidat' and ((i - c['i']) / fps >= R.confirmation_s or i == n - 1):
            s = np.arange(c['j0'], j + 1); s = s[p[s] >= R.seuil]; a = max(0, c['i'] - round(3 * fps)); w = desc[a:i + 1]
            statut, raison = juger(i, p[s].max(), np.nanmax(w) if np.isfinite(w).any() else 0)
            e = evenement(i, np.average(t_centre[s], weights=p[s]), t_centre[s[-1]], p[s].max(), statut, raison)
            if c['suite'] and events and events[-1]['statut'] == 'annule':       # même alarme du modèle, réexaminée : on met à jour au lieu de doubler
                e['debut_s'] = events[-1]['debut_s'] if statut == 'annule' else e['debut_s']; events[-1] = e
            else: events.append(e)
            etat, lent, repris = ('au_sol' if statut == 'confirme' else 'calme'), None, True
        elif etat == 'au_sol':
            if sol is None: sol = (ref[dernier], tail[dernier]) if dernier >= 0 else (np.nan, np.nan)      # référence figée pour tout l'épisode
            if vu[i] and angle[i] < R.angle_droit and not (y[i] - sol[0]) / sol[1] >= R.descente_doute:      # même preuve que pour annuler : tronc droit
                debout = i if debout is None else debout
                if (i - debout) / fps >= R.releve_s: etat, debout = 'calme', None
            else: debout = None
    return events
