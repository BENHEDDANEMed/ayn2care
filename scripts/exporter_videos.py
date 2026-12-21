"""Exporte les vidéos sources en MP4 lisibles dans un navigateur, alignées image par image sur les squelettes.

À lancer sur Kaggle (les vidéos n'y sont que là), entrées : Le2i (`*imvia*`), UR Fall (`*ur-fall*`), ayn2care-skeletons.
    python scripts/exporter_videos.py            # export puis contrôle
    python scripts/exporter_videos.py --controle # contrôle seul
(ou coller ce fichier dans une cellule d'un carnet Kaggle et l'exécuter)
Sortie : /kaggle/working/videos_test/{videos/<id>.mp4, videos.csv} et /kaggle/working/videos_test.zip

Alignement : les images sont décodées exactement comme dans A4 (imageio pour Le2i, images triées par nom pour UR Fall),
puis réencodées telles quelles. L'image k du MP4 est donc l'image k vue par A4 : sk[j] correspond à l'image idx[j].
Aucun recadrage, aucun changement de taille ni de cadence. MP4 H.264, yuv420p, sans son, faststart.
"""
import argparse, csv, glob, hashlib, os, pathlib, re, shutil
import numpy as np, imageio.v3 as iio, imageio_ffmpeg

def find(pat):
    hits = [p for p in glob.glob(f'/kaggle/input/**/{pat}', recursive=True) if os.path.isdir(p)]
    return min(hits, key=len) if hits else None

def sources(le2i, ur):
    """id -> (source, scène, type, chemin, fps d'origine) ; mêmes identifiants qu'en A4."""
    src = {}
    for v in glob.glob(f'{le2i}/**/*.avi', recursive=True):
        scene, stem = v.replace(le2i, '').split('/')[1], os.path.splitext(os.path.basename(v))[0]
        src[re.sub(r'\W+', '_', f'le2i_{scene}_{stem}')] = ('le2i', scene, 'video', v, 25)       # 25 img/s : README Le2i, comme A4
    for d, _, files in os.walk(ur):
        if any(f.lower().endswith(('.png', '.jpg')) for f in files):
            src[re.sub(r'\W+', '_', f"ur_{d.replace(ur, '').strip('/')}")] = ('ur_fall', 'ur', 'frames', d, 30)
    return src

def images(kind, path):
    """Images RGB dans l'ordre de A4."""
    if kind == 'video':
        yield from iio.imiter(path)
    else:
        for p in sorted(glob.glob(path + '/*.png') + glob.glob(path + '/*.jpg')): yield iio.imread(p)[..., :3]

def encoder(kind, path, fps, out):
    it = images(kind, path); first = next(it); h, w = first.shape[:2]
    wr = imageio_ffmpeg.write_frames(out, (w, h), fps=fps, codec='libx264', pix_fmt_in='rgb24', pix_fmt_out='yuv420p',
                                     macro_block_size=1, quality=None, ffmpeg_log_level='error',
                                     output_params=['-crf', '23', '-an', '-movflags', '+faststart'])
    wr.send(None); wr.send(np.ascontiguousarray(first[..., :3])); n = 1
    for fr in it:
        assert fr.shape[:2] == (h, w), f'{out} : taille variable'
        wr.send(np.ascontiguousarray(fr[..., :3])); n += 1
    wr.close()
    return n, w, h

def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

def controle(D, skel):
    """Contrôle demandé dans la PR #18, plus une vérification plus stricte : le nombre d'images doit être celui que A4 a lu."""
    fautes, lignes = [], list(csv.DictReader(open(D / 'videos.csv', encoding='utf-8')))
    for r in lignes:
        v = r['video_id']; z = np.load(skel / f'{v}.npz')
        n, h, l = iio.imread(D / 'videos' / f'{v}.mp4').shape[:3]
        if n != int(r['n_images']) or n <= z['idx'][-1]: fautes.append((v, "nombre d'images", n, int(z['idx'][-1])))
        if (l, h) != tuple(int(x) for x in z['size']): fautes.append((v, 'taille', (l, h), z['size'].tolist()))
        pas = round(int(r['fps']) / float(z['fps']))                              # A4 garde 1 image sur `pas`
        if not z['idx'][-1] < n <= z['idx'][-1] + pas: fautes.append((v, 'images en trop ou en moins', n, int(z['idx'][-1]), pas))
        if sha256(D / 'videos' / f'{v}.mp4') != r['sha256']: fautes.append((v, 'sha256'))
    print(len(lignes), 'vidéos contrôlées :', 'OK' if not fautes else fautes)
    return not fautes

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--controle', action='store_true'); ap.add_argument('--sortie', default='/kaggle/working/videos_test')
    a = ap.parse_known_args()[0]                                                  # parse_known_args : collable dans une cellule Kaggle
    D = pathlib.Path(a.sortie); (D / 'videos').mkdir(parents=True, exist_ok=True)
    skel = pathlib.Path(os.path.dirname(glob.glob('/kaggle/input/**/skeletons/le2i_*.npz', recursive=True)[0]))
    if not a.controle:
        le2i, ur = find('*imvia*'), find('*ur-fall*') or find('*ur_fall*'); assert le2i and ur, (le2i, ur)
        src, ids = sources(le2i, ur), sorted(p.stem for p in skel.glob('*.npz'))
        manque = [v for v in ids if v not in src]; assert not manque, f'sans source : {manque}'
        rows = []
        for i, v in enumerate(ids):
            source, scene, kind, path, fps = src[v]; out = D / 'videos' / f'{v}.mp4'
            n, w, h = encoder(kind, path, fps, str(out))
            rows.append(dict(video_id=v, source=source, scene=scene, fps=fps, n_images=n, largeur=w, hauteur=h, sha256=sha256(out)))
            if i % 20 == 0: print(f'{i + 1}/{len(ids)}', v, n, 'images')
        with open(D / 'videos.csv', 'w', newline='', encoding='utf-8') as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
        print(len(rows), 'vidéos :', sum(r['source'] == 'le2i' for r in rows), 'Le2i,', sum(r['source'] == 'ur_fall' for r in rows), 'UR Fall')
    if controle(D, skel) and not a.controle:
        shutil.make_archive(str(D), 'zip', D); print('zip :', f'{D}.zip', round(os.path.getsize(f'{D}.zip') / 2**20, 1), 'Mo')
