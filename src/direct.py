"""Détection en direct : une image à la fois -> squelettes, action reconnue et alertes. Même modèle, mêmes fenêtres de 3 s, même
second regard que pour une vidéo envoyée ; seul le découpage change, car ici le futur n'existe pas encore.

Retard à connaître : le modèle juge 3 s de mouvement, puis le second regard observe 1,5 s. L'alerte arrive donc quelques secondes
APRÈS la chute. `descente` est un signe immédiat, tiré de la seule géométrie (le bassin descend vite) : il sert à l'affichage et
ne donne jamais d'alerte."""
import numpy as np

from src.decision.decider import Reglages, decider, signaux
from src.decision.surface import adapter, appui, relation
from src.pipeline import CLASSES, FUSION_S, _resume
from src.preprocess.windows import WIN_S, make_windows
from src.suivi import SuiviRecolle, repere

FPS = 15.0                      # cadence d'entraînement : les images arrivent irrégulièrement, on les replace sur cette grille
W, PAS = int(round(WIN_S * FPS)), int(round(.5 * FPS))
TROU_MAX_S = 0.5                # entre deux images plus éloignées, on n'invente pas de mouvement
MEMOIRE_S, OUBLI_S = 20.0, 8.0  # passé relu par le second regard ; personne oubliée après cette absence
DUREE_MAX_S = 600.0             # au-delà, l'interface enregistre la séance et en ouvre une autre
CHUTE_VITE = 0.5                # bassin descendu d'un demi-tronc en 0,6 s : affichage « descente rapide » (hypothèse)
NAN = np.full((17, 3), np.nan, np.float32)


class Personne:
    def __init__(self, id_, n):
        self.id, self.n0, self.vue = id_, n, n          # n0 : première image de la grille ; vue : dernière image où elle est présente
        self.sk, self.brut, self.fenetres = [], None, []
        self.etat, self.raison, self.depuis = 'calme', None, 0
        self.traite, self.sol = -1.0, None              # instant de la dernière décision ; référence debout au moment de l'alerte

    def squelette(self, n):
        sk = np.full((n, 17, 3), np.nan, np.float32)
        if self.sk: sk[self.n0:self.n0 + len(self.sk)] = np.stack(self.sk)
        return sk


class Seance:
    def __init__(self, tracker, detecteur, reglages=Reglages(), zones=None):
        self.suivi, self.det, self.R, self.zones = SuiviRecolle(tracker), detecteur, reglages, zones
        self.suivi.reset()
        self.gens, self.parties = {}, []                # personnes suivies ; personnes sorties de l'image
        self.n, self.t, self.size, self.surfaces, self.evenements = 0, None, None, None, []

    def image(self, t, bgr):
        """`t` en secondes depuis le début, strictement croissant -> (ce qu'il faut afficher, nouveaux événements)."""
        if self.t is not None and t <= self.t: raise ValueError('images dans le désordre')
        taille = (bgr.shape[1], bgr.shape[0])
        if self.size is None: self.size, self.surfaces = taille, adapter(self.zones, taille)
        elif taille != self.size: raise ValueError("la taille de l'image a changé")
        vus, avant, nouveaux = self.suivi.step(bgr), self.t, []
        self.t = t
        for i in vus:
            if i not in self.gens: self.gens[i] = Personne(i, self.n)
        while self.n / FPS <= t:                        # remplit la grille jusqu'à cette image
            for i, p in self.gens.items(): p.sk.append(self._point(p.brut, vus.get(i), avant, t, self.n / FPS))
            self.n += 1
            if self.n >= W and self.n % PAS == 0: nouveaux += self._juger()
        for i, p in list(self.gens.items()):
            p.brut = vus.get(i)
            if p.brut is not None: p.vue = self.n
            elif self.n - p.vue > OUBLI_S * FPS: self.parties.append(self.gens.pop(i))
        return dict(t=round(t, 2), size=self.size, pret=self.n >= W,
                    personnes=[self._vue(p) for p in self.gens.values() if p.brut is not None]), nouveaux

    @staticmethod
    def _point(v, k, avant, t, g):
        """Squelette à l'instant g de la grille, entre l'image précédente v (à `avant`) et la nouvelle k (à t)."""
        if k is None: return NAN
        if v is None or t - avant > TROU_MAX_S: return np.asarray(k, np.float32) if t - g < 1 / FPS else NAN
        x = v + (g - avant) / (t - avant) * (k - v)
        x[:, 2] = np.minimum(v[:, 2], k[:, 2])          # un point absent d'un côté reste peu fiable
        return x.astype(np.float32)

    def _juger(self, fin=False):
        """Toutes les 0,5 s et pour chaque personne : une fenêtre de plus, puis le second regard."""
        out = []
        for p in self.gens.values():
            if not fin:
                sk = p.squelette(self.n)[-W:] if len(p.sk) < W else np.stack(p.sk[-W:])
                for _, x, _ in make_windows(sk, FPS):
                    p.fenetres.append(((self.n - W + W // 2) / FPS, (self.n - 1) / FPS, self.det.predict_proba(x)[0]))
            if p.etat == 'alerte':                      # une seule alerte tant que la personne ne s'est pas relevée
                if self._relevee(p): p.etat, p.raison, p.traite = 'calme', None, self.n / FPS
                continue
            debut = max(p.n0, self.n - int(MEMOIRE_S * FPS), int(p.traite * FPS) if p.sol else 0)
            seg, t0 = np.stack(p.sk[debut - p.n0:]) if p.sk[debut - p.n0:] else NAN[None], debut / FPS
            fen = [f for f in p.fenetres if f[0] >= t0]
            sig = signaux(seg, FPS, self.R)
            en_cours = False
            for e in decider([f[2] for f in fen], [f[0] - t0 for f in fen], [f[1] - t0 for f in fen], seg, FPS, self.size, self.R, sig):
                if not fin and e['t_alerte_s'] >= (len(seg) - 1) / FPS - .01:      # décision forcée par la dernière image : on attend la suite
                    en_cours = True
                    continue
                if e['t_alerte_s'] + t0 <= p.traite + .02: continue                # déjà traitée au tour précédent
                e.update({c: round(e[c] + t0, 2) for c in ('debut_s', 'fin_s', 't_alerte_s')})
                p.traite, p.raison, p.depuis = e['t_alerte_s'], e['raison'], self.n
                p.etat = 'alerte' if e['statut'] == 'confirme' else 'annule'
                if p.etat == 'alerte':
                    ok = np.flatnonzero(np.isfinite(sig[1]))
                    p.sol = (sig[1][ok[-1]], sig[2][ok[-1]]) if len(ok) else (np.nan, np.nan)
                if any(x['statut'] == e['statut'] and abs(x['debut_s'] - e['debut_s']) < FUSION_S for x in self.evenements): continue      # même incident
                e.update(numero=len(self.evenements), montre=True, personne=p,
                         surface=self.surfaces and relation(p.squelette(self.n), FPS, self.surfaces, e['debut_s'], e['fin_s']))
                self.evenements.append(e); out.append(e)
                if p.etat == 'alerte': break
            if p.etat != 'alerte':
                if en_cours: p.etat, p.raison = 'verification', None
                elif p.etat == 'verification' or (p.etat == 'annule' and self.n - p.depuis > 3 * FPS): p.etat, p.raison = 'calme', None
        return out

    def _relevee(self, p):
        """Même preuve que le second regard : tronc droit et bassin remonté pendant `releve_s`."""
        y, _, _, angle, _ = signaux(np.stack(p.sk[-int(3 * FPS):]), FPS, self.R)
        u = int(self.R.releve_s * FPS); y, angle = y[-u:], angle[-u:]
        return len(y) == u and bool(np.isfinite(y).all() and (angle < self.R.angle_droit).all()) and not bool(((y - p.sol[0]) / p.sol[1] >= self.R.descente_doute).any())

    def _vue(self, p):
        """Ce que l'interface dessine pour une personne présente."""
        r = [repere(k) for k in p.sk[-10:]]
        descente = len(r) == 10 and r[0] and r[-1] and (r[-1][0][1] - r[0][0][1]) / max(r[0][1], 1) >= CHUTE_VITE
        frais = p.fenetres and self.n / FPS - p.fenetres[-1][1] <= 1.0
        return dict(id=int(p.id), points=[[round(float(v), 2) for v in q] for q in p.brut],
                    etat='descente' if descente and p.etat in ('calme', 'annule') else p.etat, raison=p.raison,
                    scores={c: round(float(v), 4) for c, v in zip(CLASSES, p.fenetres[-1][2])} if frais else None,
                    surface=appui(p.brut, self.surfaces)[0] if self.surfaces else None)

    def terminer(self):
        """-> (résultat au format de `pipeline.py`, squelette montré, derniers événements). La personne de l'alerte, sinon la plus présente."""
        nouveaux = self._juger(fin=True) if self.n >= W else []
        conf = [e for e in self.evenements if e['statut'] == 'confirme'] or self.evenements
        tous = self.parties + list(self.gens.values())
        p = max(conf, key=lambda e: e['confiance'])['personne'] if conf else max(tous, key=lambda p: sum(np.isfinite(k[0, 0]) for k in p.sk), default=None)
        for e in self.evenements: e['montre'] = e.pop('personne') is p
        sk, fen = (p.squelette(self.n), p.fenetres) if p else (np.full((self.n, 17, 3), np.nan, np.float32), [])
        courbe = [dict(t=round(a, 2), t_dispo=round(b, 2), probas={c: round(float(v), 4) for c, v in zip(CLASSES, q)}) for a, b, q in fen]
        return dict(duree_s=round(self.n / FPS, 2), fps=FPS, n_fenetres=len(fen), complete_s=0.0,
                    couverture_squelette=round(float(np.isfinite(sk[:, :, 0]).any(1).mean()), 3) if self.n else 0.0,
                    courbe=courbe, evenements=self.evenements, resume=_resume(self.evenements, courbe, bool(fen)), zones=self.surfaces,
                    n_personnes=len(tous), modele=dict(version=self.det.version, sha256=self.det.sha256)), sk, nouveaux
