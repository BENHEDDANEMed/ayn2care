"""Prépare les vidéos et les modèles de test de la page « Chambres en direct ».
Usage : python scripts/preparer_chambres.py dossier      (dossier : `videos/<video_id>.mp4` de Mohamed, ou `fall-01-cam0.mp4` du site UR Fall)

Vidéos -> data/videos/<video_id>.mp4, réencodées avec une image clé toutes les 8 images : la page saute d'une image à l'autre sans attendre.
UR Fall officiel met la profondeur à gauche et la couleur à droite : seule la couleur est gardée. Une vidéo dont les images ne
correspondent pas au squelette est refusée, sinon le dessin tomberait à côté de la personne.
Modèles -> models/modeles_test/<scène>.onnx : chacun entraîné SANS cette scène (data/processed/modeles_hors_scene, graine 0)."""
import hashlib, json, pathlib, re, subprocess, sys
import numpy as np
R = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / 'scripts')]
from src.surveillance import MODELES_TEST, SOURCE, VIDEOS

SCENES = ('Coffee_room_01', 'Coffee_room_02', 'Home_01', 'Home_02', 'ur')


def videos(dossier):
    import imageio.v3 as iio, imageio_ffmpeg
    VIDEOS.mkdir(parents=True, exist_ok=True)
    for f in sorted(pathlib.Path(dossier).rglob('*.mp4')):
        m = re.fullmatch(r'(fall|adl)-(\d\d)-cam0', f.stem); v = f'ur_UR_fall_detection_dataset_cam0_rgb_{m[1]}_{m[2]}_cam0_rgb' if m else f.stem
        if not (SOURCE / f'{v}.npz').exists(): print('ignorée, squelette inconnu :', f.name); continue
        n = iio.imread(f).shape[0]; fin = int(np.load(SOURCE / f'{v}.npz')['idx'][-1])
        if not fin < n <= fin + 4: print(f'REFUSÉE, {n} images pour un squelette qui finit à {fin} :', f.name); continue
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-v', 'error', '-i', str(f), *(['-vf', 'crop=iw/2:ih:iw/2:0'] if m else []), '-an', '-c:v', 'libx264', '-crf', '21',
                        '-g', '8', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(VIDEOS / f'{v}.mp4')], check=True)
        print('prête :', v)


def modeles():
    source = R / 'data' / 'processed' / 'modeles_hors_scene'
    manque = [f.name for f in (source / f'3.0_{s}_g0.pt' for s in SCENES) if not f.exists()]
    if manque:
        print(f"Modèles de test non préparés, fichiers absents de {source.relative_to(R)} : {', '.join(manque)}.\n"
              "La page « Chambres en direct » marche sans eux, avec le modèle final, et n'affiche pas « Vrai test ».")
        return
    import torch, etude_reglages as E
    from src.model.detector import FallDetector
    from torch.onnx._internal.torchscript_exporter import onnx_proto_utils
    onnx_proto_utils._add_onnxscript_fn = lambda proto, _: proto      # évite d'installer `onnx` : ce modèle n'a aucune fonction onnxscript, et l'écart est vérifié
    dossier = MODELES_TEST.with_suffix(''); dossier.mkdir(exist_ok=True); fiche = {}
    x = torch.randn(4, 32, 17, 3)
    for s in SCENES:
        m = E.Reseau(E.BASE, 6); m.load_state_dict(torch.load(source / f'3.0_{s}_g0.pt', map_location='cpu', weights_only=True)); m.eval(); f = dossier / f'{s}.onnx'
        torch.onnx.export(m, x[:1], str(f), input_names=['skeleton'], output_names=['logits'], dynamic_axes={'skeleton': {0: 'b'}, 'logits': {0: 'b'}}, opset_version=17, dynamo=False)
        ecart = np.abs(FallDetector(str(f)).predict_proba(x.numpy()) - E.predire(m, x)).max(); assert ecart < 1e-4, (s, ecart)
        fiche[s] = dict(sha256=hashlib.sha256(f.read_bytes()).hexdigest(), seuil=.5); print(f'modèle sans {s} : écart ONNX / PyTorch {ecart:.1e}')
    final = hashlib.sha256((R / 'models' / 'model.onnx').read_bytes()).hexdigest()
    MODELES_TEST.write_text(json.dumps(dict(nom='GRU, une scène laissée de côté', final_sha256=final, modeles=fiche), ensure_ascii=False, indent=1), 'utf-8')


if __name__ == '__main__':
    if len(sys.argv) > 1: videos(sys.argv[1])
    if not MODELES_TEST.exists(): modeles()
