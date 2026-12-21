"""Met en service un nouveau modèle, sans risque : essayé d'abord, ancien gardé, API pas redémarrée.
Usage : python scripts/installer_modele.py <model_final.onnx> [--nom="GRU V2"] [--seuil=0.45]
        python scripts/installer_modele.py --retour          (remet le modèle précédent)

Vérifie le contrat §5 (entrée skeleton, 6 classes), la vitesse, et le comportement sur deux scénarios synthétiques. Ce n'est PAS une mesure de
performance : pour cela, scripts/comparer_modeles.py."""
import json, os, pathlib, shutil, sys, time
import numpy as np
RACINE = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(RACINE)); sys.path.insert(0, str(RACINE / 'ui'))
from src.model.vivant import essayer, lire_fiche
from src.pipeline import analyser_squelette, charger_detecteur


def installer(source, dossier=RACINE / 'models', nom=None, seuil=None):
    """-> détecteur installé. ValueError si le fichier est refusé : rien n'est alors modifié."""
    source, dossier = pathlib.Path(source), pathlib.Path(dossier); cible, fiche = dossier / 'model.onnx', dossier / 'model.json'
    if not source.exists(): raise ValueError(f'fichier introuvable : {source}')
    if seuil is not None and not 0 < seuil < 1: raise ValueError('seuil attendu entre 0 et 1')
    try: det = charger_detecteur(source)
    except Exception as ex: raise ValueError(f'fichier ONNX illisible : {str(ex)[:160]}') from ex
    essayer(det); X = np.zeros((1, 32, 17, 3), np.float32); t = time.perf_counter()
    for _ in range(20): det.predict_proba(X)
    ms = (time.perf_counter() - t) * 50; print(f'contrat respecté, {ms:.1f} ms par fenêtre, empreinte {det.version}')
    from demo.scenarios import SCENARIOS, squelette
    for cle, attendu in (('chute', 'chute'), ('assise', 'pas_de_chute')):
        v = analyser_squelette(squelette(SCENARIOS[cle]['points']), 15., (320, 240), det)['resume']['verdict']; print(f'scénario « {cle} » : {v}' + ('' if v == attendu else f'   ATTENTION, attendu {attendu}'))
    neuf = dossier / 'model.onnx.nouveau'; shutil.copyfile(source, neuf); avant = dossier / 'precedent'      # copie complète d'abord, échange ensuite
    if cible.exists():
        avant.mkdir(exist_ok=True); shutil.copyfile(cible, avant / 'model.onnx'); (avant / 'model.json').unlink(missing_ok=True)
        if fiche.exists(): shutil.copyfile(fiche, avant / 'model.json')
    if nom or seuil is not None: fiche.write_text(json.dumps(dict(nom=nom, seuil=seuil), ensure_ascii=False), 'utf-8')
    else: fiche.unlink(missing_ok=True)      # la fiche de l'ancien modèle (son seuil) ne vaut pas pour le nouveau
    os.replace(neuf, cible); return det


def main(args):
    opts = dict(a[2:].split('=', 1) for a in args if a.startswith('--') and '=' in a); pos = [a for a in args if not a.startswith('--')]
    try:
        if '--retour' in args:
            avant = RACINE / 'models' / 'precedent' / 'model.onnx'
            if not avant.exists(): raise ValueError("aucun modèle précédent n'est gardé")
            tampon = avant.with_name('retour.onnx'); shutil.copyfile(avant, tampon); f = lire_fiche(avant)
            try: installer(tampon, nom=f.get('nom'), seuil=f.get('seuil'))
            finally: tampon.unlink()
        elif len(pos) != 1: sys.exit(__doc__)
        else: installer(pos[0], nom=opts.get('nom'), seuil=float(opts['seuil']) if 'seuil' in opts else None)
    except ValueError as ex: sys.exit(f"REFUSÉ, rien n'a changé : {ex}")
    print("En service : l'API le prend en compte toute seule. Refaire ensuite models/budget_seuils.json, s'il existe : il dépend du modèle.")


if __name__ == '__main__': main(sys.argv[1:])
