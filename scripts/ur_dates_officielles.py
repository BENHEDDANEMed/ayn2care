"""Remplace les dates estimées des chutes UR Fall par les étiquettes officielles (urfall-cam0-falls.csv).

Fichier à télécharger : https://fenix.ur.edu.pl/~mkepski/ds/data/urfall-cam0-falls.csv (dans data/raw/, non versionné).
Étiquette par image : -1 debout, 0 en train de tomber, 1 au sol. L'image n du fichier (à partir de 1) est notre image n-1.
La phase 0 dure toujours 30 images (1 s) avant l'arrivée au sol : seule la fin de la chute est une vraie annotation.

Lancer : python scripts/ur_dates_officielles.py data/raw/urfall-cam0-falls.csv data/processed/events.csv sortie.csv
"""
import sys
import pandas as pd

ID = 'ur_UR_fall_detection_dataset_cam0_rgb_fall_{:02d}_cam0_rgb'


def dates_officielles(csv):
    c = pd.read_csv(csv, header=None).iloc[:, :3]
    c.columns = ['seq', 'image', 'etiquette']
    tombe = c[c.etiquette == 0].groupby('seq').image.agg(['min', 'max'])
    return {ID.format(int(s.split('-')[1])): (int(a) - 1, int(b) - 1) for s, (a, b) in tombe.iterrows()}


def main(csv, events, sortie):
    off, ev = dates_officielles(csv), pd.read_csv(events)
    ur = ev.source == 'ur_fall'
    assert set(ev.video_id[ur]) <= set(off), 'chute UR sans étiquette officielle'
    av = ev[ur].set_index('video_id')[['start', 'end']]
    ev.loc[ur, ['start', 'end']] = [off[v] for v in ev.video_id[ur]]
    ev.loc[ur, 'methode'] = 'etiquette_officielle'
    ev.to_csv(sortie, index=False)
    ap = ev[ur].set_index('video_id')[['start', 'end']]
    fps = ev.fps[ur].iloc[0]
    print(f"{ur.sum()} chutes UR redatées | début estimé en retard de {(av.start - ap.start).mean() / fps:.2f} s en moyenne | "
          f"fin : écart moyen {(av.end - ap.end).abs().mean() / fps:.2f} s | {len(off) - ur.sum()} chutes UR absentes de {events}")


if __name__ == '__main__':
    main(*sys.argv[1:4])
