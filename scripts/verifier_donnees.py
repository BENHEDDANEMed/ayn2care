"""Contrôle un découpage AVANT tout entraînement : fuites, copies, gestes absents, test verrouillé.
Usage : python scripts/verifier_donnees.py splits_v2.csv [--squelettes data/processed/skeletons]
Colonnes : video, dataset, sujet (vide ou -1 si inconnu), role (entrainement | test_verrouille), classes (noms séparés par « | »).
Affiche l'empreinte SHA-256 à noter dans la PR. Code de sortie 1 s'il reste une erreur."""
import argparse, csv, hashlib, pathlib, sys
import numpy as np
R = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from src.evaluation.generalisation import verifier


def empreinte(f):
    with np.load(f) as z: return hashlib.sha256(z['sk'].tobytes()).hexdigest()


def main():
    a = argparse.ArgumentParser(); a.add_argument('splits'); a.add_argument('--squelettes'); a = a.parse_args(); brut = pathlib.Path(a.splits).read_bytes()
    lignes = list(csv.DictReader(brut.decode('utf-8-sig').splitlines())); err = verifier(lignes, {f.stem: empreinte(f) for f in pathlib.Path(a.squelettes).glob('*.npz')} if a.squelettes else None)
    print(f'{len(lignes)} vidéos | SHA-256 {hashlib.sha256(brut).hexdigest()}'); print('\n'.join('ERREUR : ' + e for e in err) or 'Aucune erreur trouvée.'); sys.exit(bool(err))


if __name__ == '__main__': main()
