"""Le modèle en service : relu dès que `models/model.onnx` change, sans redémarrer l'API.

Un nouveau fichier est d'abord ESSAYÉ (contrat §5 : entrée skeleton (B, 32, 17, 3), sortie (B, 6)). S'il est illisible ou d'une
autre forme, l'ancien modèle reste en service et `erreur` dit pourquoi. `models/model.json`, facultatif, accompagne le modèle :
{"nom": "GRU V2", "seuil": 0.45}. Un modèle qui lit autre chose que le squelette (image, scène) demande de modifier `pipeline.py`."""
import json, pathlib, threading
import numpy as np


def essayer(det):
    """Lève ValueError si le modèle ne respecte pas le contrat."""
    X = np.random.default_rng(0).normal(size=(3, 32, 17, 3)).astype(np.float32)
    try: P = np.asarray(det.predict_proba(X))
    except Exception as ex: raise ValueError(f"le modèle n'accepte pas l'entrée du contrat, skeleton (B, 32, 17, 3) : {str(ex)[:160]}") from ex
    if P.shape != (3, 6): raise ValueError(f'sortie {P.shape}, attendu (3, 6) pour 3 fenêtres : une colonne par classe du contrat')
    if not np.isfinite(P).all() or not np.allclose(P.sum(1), 1, atol=1e-3): raise ValueError('sortie non numérique')
    return det


def lire_fiche(chemin):
    """model.json -> dict(nom, seuil). Absent : vide. Mal écrit : ValueError."""
    f = pathlib.Path(chemin).with_suffix('.json')
    if not f.exists(): return {}
    try: d = json.loads(f.read_text('utf-8-sig')); s = d.get('seuil')
    except (ValueError, AttributeError) as ex: raise ValueError(f'{f.name} illisible') from ex
    if s is not None and not (isinstance(s, (int, float)) and 0 < s < 1): raise ValueError(f'{f.name} : seuil attendu entre 0 et 1')
    return dict(nom=str(d['nom'])[:80] if d.get('nom') else None, seuil=s)


class ModeleVivant:
    def __init__(self, chemin, charger):
        """`charger(chemin)` -> détecteur (moteur de démonstration si le fichier est absent)."""
        self.chemin, self.charger, self.verrou = pathlib.Path(chemin), charger, threading.Lock()
        self.det, self.fiche, self.erreur, self.signature = None, {}, None, None
        self.actuel()

    def _signature(self):
        s = []
        for f in (self.chemin, self.chemin.with_suffix('.json')):
            try: st = f.stat(); s.append((st.st_mtime_ns, st.st_size))
            except OSError: s.append(None)
        return tuple(s)

    def actuel(self):
        """-> détecteur en service, après relecture si le fichier a changé. Une copie en cours échoue, puis est réessayée quand elle est finie."""
        with self.verrou:
            sig = self._signature()
            if sig != self.signature:
                self.signature = sig
                try: det, fiche = essayer(self.charger(self.chemin)), lire_fiche(self.chemin); self.det, self.fiche, self.erreur = det, fiche, None
                except Exception as ex:
                    self.erreur = str(ex)[:300]
                    if self.det is None: self.det = self.charger(self.chemin.with_name('absent.onnx'))      # démarrage avec un fichier abîmé : moteur de démonstration, signalé
            return self.det
