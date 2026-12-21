"""Prototype de la surveillance d'une clinique : une caméra par chambre, toutes suivies en même temps, alerte au moment où elle est décidée.

Les caméras sont simulées : chaque chambre rejoue, à vitesse réelle, la vidéo d'une vraie personne (Le2i, UR Fall). Les fenêtres et le
second regard sont ceux du direct (`Seance`) et ne connaissent pas la suite. Seule la pose est déjà extraite : sans carte graphique, ce
poste ne peut la calculer que pour une caméra à la fois.

Vrai test : si `models/modeles_test.json` accompagne le modèle en service, chaque vidéo est jugée par un modèle entraîné SANS sa scène.
Limite (audit V2) : Coffee_room_01 et 02 sont la même pièce, Home_01 et 02 aussi. La vidéo est inconnue du modèle, pas toujours la pièce."""
import functools
import json
import pathlib
import re

import numpy as np

from src.direct import Seance
from src.suivi import repere

RACINE = pathlib.Path(__file__).resolve().parents[1]
SOURCE, VIDEOS = RACINE / 'data' / 'processed' / 'skeletons', RACINE / 'data' / 'videos'
MODELES_TEST = RACINE / 'models' / 'modeles_test.json'
CHAMBRES_MAX = 12                                        # limite de ce poste, sans carte graphique
DECALAGE_S = 3.0                                         # les chambres démarrent l'une après l'autre : les vidéos sont courtes
MOUVEMENT = 0.15                                         # déplacement moyen des points en 1 s, en longueurs de tronc : affichage seulement (hypothèse)
_UR, _LE2I = re.compile(r'^ur_.*_(fall|adl)_(\d+)_cam0_rgb$'), re.compile(r'^le2i_(.+)_video_(\d+)_$')


def scene(video):
    m = _LE2I.match(video)
    return m[1] if m else 'ur'


def catalogue(source=SOURCE, videos=VIDEOS):
    """Toutes les vidéos du projet -> [dict(id, nom, chute, image)], celles qui ont une image d'abord."""
    evenements = source.parent / 'events.csv'
    dates = {l.split(',')[0] for l in evenements.read_text('utf-8').splitlines()[1:]} if evenements.exists() else set()
    out = []
    for f in sorted(source.glob('*.npz')) if source.exists() else []:
        ur, le2i = _UR.match(f.stem), _LE2I.match(f.stem)
        if not (ur or le2i): continue
        lieu, n = ('UR Fall', int(ur[2])) if ur else (le2i[1].replace('_', ' '), int(le2i[2]))
        chute = f.stem in dates or bool(ur and ur[1] == 'fall')
        out.append(dict(id=f.stem, nom=f"{lieu}, {'chute' if chute else 'sans chute'} {n}", chute=chute, image=(videos / f'{f.stem}.mp4').exists(), ordre=(lieu, not chute, n)))
    out.sort(key=lambda v: (not v['image'], v['ordre']))
    return [{k: v[k] for k in ('id', 'nom', 'chute', 'image')} for v in out]


@functools.lru_cache(maxsize=2)
def _squelettes(source):
    out = {}
    for f in sorted(source.glob('*.npz')):
        with np.load(f) as z: out[f.stem] = z['sk'][..., :2].astype(np.float32), float(z['fps'])
    return out


def enregistrement(sk, fps, source=SOURCE, videos=VIDEOS):
    """Vidéo du projet d'où vient ce squelette, si son image est sur ce poste, sinon None.
    Reconnue par le mouvement lui-même (écart médian sous 2 pixels) : le squelette dessiné tombe donc forcément sur la personne.
    Une vidéo envoyée par un utilisateur reste effacée : seules celles déjà rangées dans `data/videos` peuvent être montrées."""
    xy = np.asarray(sk, np.float32)[..., :2]
    vues = np.flatnonzero(np.isfinite(xy[..., 0]).sum(1) >= 8)
    if len(vues) < fps or not source.exists(): return None                # moins d'une seconde visible : trop peu pour être sûr
    vues = vues[np.linspace(0, len(vues) - 1, 40).astype(int)]
    meilleur = (2.0, None)
    for nom, (ref, f) in _squelettes(source).items():
        j = np.floor(vues / fps * f + 1e-3).astype(int)
        if len(xy) / fps > len(ref) / f + .5 or j[-1] >= len(ref) + 1: continue
        d = np.abs(xy[vues] - ref[np.minimum(j, len(ref) - 1)])
        d = d[np.isfinite(d)]
        if len(d) > 300 and np.median(d) < meilleur[0]: meilleur = float(np.median(d)), nom
    return meilleur[1] if meilleur[1] and (videos / f'{meilleur[1]}.mp4').exists() else None


def par_defaut(liste):
    """Les vidéos avec image d'abord si elles sont peu nombreuses, puis une chute pour deux activités calmes, prises dans tous les lieux.
    Au-delà de 12 images, tout suit ce mélange : les premières de la liste viennent d'une pièce qui ne contient que des chutes."""
    out = [v['id'] for v in liste if v['image']]
    if len(out) > CHAMBRES_MAX: out = []
    calmes, chutes = ([v['id'] for v in liste if v['id'] not in out and v['chute'] == c and v['id'].startswith('le2i')] for c in (False, True))
    calmes, chutes = calmes[::max(1, len(calmes) // 8)], chutes[::max(1, len(chutes) // 4)]
    while len(out) < CHAMBRES_MAX and (calmes or chutes):
        out += calmes[:2] + chutes[:1]
        calmes, chutes = calmes[2:], chutes[1:]
    return out[:CHAMBRES_MAX]


def bouge(seance):
    """Analyse du mouvement : les points du corps se déplacent-ils depuis une seconde ?"""
    for p in seance.gens.values():
        if len(p.sk) < 16 or not (r := repere(p.sk[-1])): continue
        d = np.linalg.norm(p.sk[-1][:, :2] - p.sk[-16][:, :2], axis=1)
        if np.isfinite(d).any() and np.nanmean(d) / max(r[1], 1) > MOUVEMENT: return True
    return False


def detecteur_de_test(video, final, fiche=MODELES_TEST):
    """-> (détecteur, vrai si la vidéo lui est inconnue). Les modèles de test ne valent que pour le modèle final qu'ils accompagnent."""
    from src.pipeline import charger_detecteur
    try:
        d, s = json.loads(fiche.read_text('utf-8')), scene(video)
        if d['final_sha256'] != final.sha256: return final, False
        det = charger_detecteur(fiche.with_suffix('') / f'{s}.onnx')
        return (det, True) if det.sha256 == d['modeles'][s]['sha256'] else (final, False)
    except (OSError, ValueError, KeyError, TypeError):
        return final, False


class Rejeu:
    """Même interface que `PoseTracker`, mais la pose vient de l'enregistrement."""
    def __init__(self, sk): self.sk, self.i = sk, 0
    def reset(self): self.i = 0
    def step(self, _):
        k = self.sk[self.i]
        return {1: k} if np.isfinite(k[:, 0]).any() else {}


class Camera:
    def __init__(self, chambre, fichier, detecteur, reglages, zones=None, test=False, image=False, retard=0.0):
        with np.load(fichier) as z:
            sk, self.fps, (w, h) = z['sk'].astype(np.float32), float(z['fps']), (int(v) for v in z['size'])
        self.chambre, self.video, self.test, self.image, self.retard = chambre, fichier.stem, test, image, retard
        self.fini, self.vue, self.lues, self.mouvement, self.alerte = False, None, 0, False, None
        self.rejeu = Rejeu(sk)
        self.seance = Seance(self.rejeu, detecteur, reglages, zones)
        self.vide = np.empty((h, w, 0), np.uint8)        # seule la taille sert

    def avancer(self, t):
        """Lit toutes les images arrivées jusqu'à l'instant t -> nouveaux événements. Aucune n'est sautée : le résultat ne dépend pas
        de la charge du poste (des images perdues ont créé une fausse alerte pendant les essais)."""
        t -= self.retard
        nouveaux, dernier = [], min(int(np.floor(t * self.fps)), len(self.rejeu.sk) - 1)
        while self.lues <= dernier:
            self.rejeu.i = self.lues
            self.vue, e = self.seance.image(self.lues / self.fps, self.vide)
            nouveaux += e
            self.alerte = next((x['raison'] for x in e if x['statut'] == 'confirme'), self.alerte)
            self.lues += 1
        self.fini = t * self.fps >= len(self.rejeu.sk)
        self.mouvement = not self.fini and bouge(self.seance)
        return nouveaux

    def conclure(self, evenements):
        """Décision prise sur la dernière image : la chambre doit l'afficher aussi."""
        for e in evenements:
            if e['statut'] == 'confirme': self.alerte = e['raison']
            for p in self.vue['personnes'] if self.vue else []:
                p.update(etat='alerte' if e['statut'] == 'confirme' else 'annule', raison=e['raison'])
        for p in self.vue['personnes'] if self.vue else []:      # « descente » n'est qu'un signe du moment : sans suite, elle ne reste pas affichée
            if p['etat'] == 'descente': p['etat'] = 'calme'


def ouvrir(choix, detecteur, reglages, zones=lambda chambre: None, source=SOURCE, videos=VIDEOS, decalage=DECALAGE_S):
    """`choix` : video_id à jouer, une chambre pour chacun ; vide = choix par défaut. FileNotFoundError si l'un d'eux n'est pas sur ce poste."""
    connues = {v['id']: v for v in catalogue(source, videos)}
    choix = choix or par_defaut(list(connues.values()))
    if not choix or not set(choix) <= set(connues): raise FileNotFoundError('enregistrement inconnu')
    cameras = []
    for n, v in enumerate(choix[:CHAMBRES_MAX]):
        c = str(101 + n)
        det, test = detecteur_de_test(v, detecteur)
        cameras.append(Camera(c, source / f'{v}.npz', det, reglages, zones(c), test, connues[v]['image'], n * decalage))
    return cameras
