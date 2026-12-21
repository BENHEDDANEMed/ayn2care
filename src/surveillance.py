"""Prototype de la surveillance d'une clinique : une caméra par chambre, toutes suivies en même temps, alerte au moment où elle est décidée.

Les caméras sont simulées : chaque chambre rejoue, à vitesse réelle, le squelette d'une vraie personne filmée (Le2i). Le modèle, les
fenêtres et le second regard sont ceux du direct (`Seance`) et ne connaissent pas la suite de l'enregistrement. Seule la pose est
déjà extraite : sans carte graphique, ce poste ne peut la calculer que pour une caméra à la fois. Ces vidéos ont servi à
l'entraînement : elles montrent le fonctionnement, pas la performance."""
import pathlib

import numpy as np

from src.direct import Seance

SOURCE = pathlib.Path(__file__).resolve().parents[1] / 'data' / 'processed' / 'skeletons'
CHAMBRES = {                                             # une chute vers 25 s, une personne qui se relève, deux chambres calmes
    '101': 'le2i_Coffee_room_02_video_61_', '102': 'le2i_Coffee_room_01_video_43_',
    '103': 'le2i_Coffee_room_02_video_59_', '104': 'le2i_Coffee_room_02_video_70_'}


class Rejeu:
    """Même interface que `PoseTracker`, mais la pose vient de l'enregistrement."""
    def __init__(self, sk): self.sk, self.i = sk, 0
    def reset(self): self.i = 0
    def step(self, _):
        k = self.sk[self.i]
        return {1: k} if np.isfinite(k[:, 0]).any() else {}


class Camera:
    def __init__(self, chambre, fichier, detecteur, reglages, zones=None):
        with np.load(fichier) as z:
            sk, self.fps, (w, h) = z['sk'].astype(np.float32), float(z['fps']), (int(v) for v in z['size'])
        self.chambre, self.fini, self.vue = chambre, False, None
        self.rejeu, self.lues = Rejeu(sk), 0
        self.seance = Seance(self.rejeu, detecteur, reglages, zones)
        self.image = np.empty((h, w, 0), np.uint8)       # seule la taille sert

    def avancer(self, t):
        """Lit toutes les images arrivées jusqu'à l'instant t -> nouveaux événements. Aucune n'est sautée : le résultat ne dépend pas
        de la charge du poste (des images perdues ont créé une fausse alerte pendant les essais)."""
        nouveaux, dernier = [], min(int(t * self.fps), len(self.rejeu.sk) - 1)
        while self.lues <= dernier:
            self.rejeu.i = self.lues
            self.vue, e = self.seance.image(self.lues / self.fps, self.image)
            nouveaux += e
            self.lues += 1
        self.fini = t * self.fps >= len(self.rejeu.sk)
        return nouveaux


def ouvrir(detecteur, reglages, zones=lambda chambre: None, source=SOURCE):
    """-> une caméra par chambre. FileNotFoundError si les enregistrements ne sont pas sur ce poste."""
    return [Camera(c, source / f'{f}.npz', detecteur, reglages, zones(c)) for c, f in CHAMBRES.items()]
