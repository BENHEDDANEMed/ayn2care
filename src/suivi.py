"""Recolle les identifiants du suivi. Pendant une chute, ByteTrack perd souvent la personne puis lui donne un NOUVEL identifiant :
la descente est alors coupée en deux et aucune moitié ne ressemble à une chute.

Règle : un identifiant nouveau, apparu au plus `TROU` images après la disparition d'une personne et à moins de `DISTANCE` longueurs
de tronc de son dernier bassin, est cette même personne. Causal. `DISTANCE` vient de la géométrie : debout, le bassin est à 1,75 tronc
du sol ; un corps qui bascule autour des pieds déplace donc son bassin de 1,75 x racine de 2, soit 2,5 troncs, plus 10 % de marge.
Effet mesuré sur 14 vidéos seulement (9 chutes difficiles, 5 sans chute), mesure de Mohamed du 21/12/2026 : aucune alerte gagnée ni perdue,
deux instants décalés de 0,2 et 0,3 s, bassin vu sur bien plus d'images. Aucun chiffre publié ne l'inclut (squelettes déjà extraits)."""
import numpy as np

TROU, DISTANCE, MIN_CONF = 15, 2.75, 0.3


def repere(k):
    """(17, 3) -> (centre du bassin, longueur du tronc), ou None si bassin ou épaules manquent."""
    vu = np.nan_to_num(k[:, 2]) >= MIN_CONF
    h, e = [j for j in (11, 12) if vu[j]], [j for j in (5, 6) if vu[j]]
    if not h or not e: return None
    c = k[h, :2].mean(0)
    return c, float(np.linalg.norm(k[e, :2].mean(0) - c))


class SuiviRecolle:
    """S'utilise à la place de `PoseTracker` : mêmes méthodes `reset` et `step`."""
    def __init__(self, tracker): self.tracker = tracker; self.oublier()
    def oublier(self): self.n, self.alias, self.vus = 0, {}, {}                      # vus : personne -> (image, bassin, tronc)
    def reset(self): self.tracker.reset(); self.oublier()

    def step(self, image):
        d = self.tracker.step(image); self.n += 1; out = {}
        presents = {self.alias[i] for i in d if i in self.alias}
        for i, k in d.items():
            r = repere(k)
            if i not in self.alias:
                proche = (np.inf, i)
                for p, (n, c, tronc) in self.vus.items():
                    if r and p not in presents and self.n - n <= TROU: proche = min(proche, (float(np.linalg.norm(r[0] - c)) / max(tronc, 1), p))
                self.alias[i] = proche[1] if proche[0] <= DISTANCE else i
                presents.add(self.alias[i])
            p = self.alias[i]; out[p] = k
            if r: self.vus[p] = (self.n, r[0], max(r[1], self.vus[p][2] * .98 if p in self.vus else 0))      # le tronc raccourcit dans l'image pendant la chute
        return out
