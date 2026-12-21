"""Lance toute l'application : API, interface, navigateur. Sous Windows : double-clic sur demarrer.cmd. Arrêt : Ctrl + C.

- vérifie d'abord ce qui manque, et dit quelle commande le corrige ;
- demande avant d'installer les modules de l'interface ;
- réutilise une API ou une interface déjà ouvertes au lieu d'échouer sur un port occupé ;
- relance l'API si elle s'arrête, ou quand le code de api/ ou src/ change (après une fusion, par exemple) ;
- un nouveau models/model.onnx est pris en compte sans rien relancer (src/model/vivant.py).

Options : --sans-navigateur, --demo (données séparées, data/api_demo)."""
import importlib.util
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

RACINE = pathlib.Path(__file__).resolve().parent
UI = RACINE / 'ui'
API, PAGE = 'http://127.0.0.1:8000/health', 'http://127.0.0.1:5173/'
MODULES = ['fastapi', 'uvicorn', 'multipart', 'numpy', 'onnxruntime', 'ultralytics', 'lap', 'imageio', 'imageio_ffmpeg', 'PIL']


def lire(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.read()
    except OSError:
        return None


def occupe(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(('127.0.0.1', port)) == 0


def notre_api():
    try:
        return json.loads(lire(API) or b'{}').get('etat') == 'ok'
    except ValueError:
        return False


def notre_page():
    return b'AYN' in (lire(PAGE) or b'')


def attendre(pret, processus, secondes):
    fin = time.time() + secondes
    while time.time() < fin:
        if pret():
            return True
        if processus and processus.poll() is not None:
            return False
        time.sleep(.5)
    return False


def arreter(p):
    """Le processus et ses enfants (rechargement d'uvicorn, par exemple), rien d'autre."""
    if p and p.poll() is None:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
        else:
            p.terminate()


def code():
    """Dates des fichiers Python de l'API. Le rechargement d'uvicorn se bloque sous Windows sans console : on le fait ici."""
    return {f: f.stat().st_mtime_ns for d in ('api', 'src') for f in (RACINE / d).rglob('*.py')}


def valide(fichiers):
    for f in fichiers:
        try:
            compile(f.read_bytes(), str(f), 'exec')
        except (SyntaxError, ValueError) as ex:
            print(f"Code non rechargé, l'ancienne version continue : {ex}")
            return False
    return True


def preparer():
    manque = [m for m in MODULES if importlib.util.find_spec(m) is None]
    if manque:
        sys.exit(f'Modules Python absents : {", ".join(manque)}\nLancer : "{sys.executable}" -m pip install -r requirements.txt -r api/requirements.txt')
    node, npm = shutil.which('node'), shutil.which('npm')
    if not node or not npm:
        sys.exit('Node.js est absent : installer Node 22 (https://nodejs.org), puis relancer.')
    installe, voulu = UI / 'node_modules' / '.package-lock.json', UI / 'package-lock.json'
    if not installe.exists() or installe.stat().st_mtime < voulu.stat().st_mtime:
        try:
            accord = input("Modules de l'interface absents ou anciens. Les télécharger maintenant (npm ci, remplace ui/node_modules) ? [o/N] ")
        except EOFError:                                        # lancé sans clavier : on n'installe rien
            accord = ''
        if accord.strip().lower() not in ('o', 'oui'):
            sys.exit('Rien n\'a été installé. Lancer : cd ui, puis npm ci. Relancer ensuite demarrer.')
        if subprocess.run([npm, 'ci', '--no-audit', '--no-fund'], cwd=UI).returncode:
            sys.exit("npm ci a échoué : vérifier la connexion Internet, fermer l'interface si elle est ouverte, puis relancer.")
        installe.touch()
    subprocess.run([sys.executable, str(UI / 'demo' / 'scenarios.py')], cwd=RACINE)
    if not (RACINE / 'models' / 'model.onnx').exists():
        print('models/model.onnx absent : moteur de démonstration, signalé dans la page.')
    return node


def main():
    node, env = preparer(), dict(os.environ, PYTHONUTF8='1')
    if '--demo' in sys.argv:
        env['AYN2_DATA'] = str(RACINE / 'data' / 'api_demo')
    lancer_api = lambda: subprocess.Popen([sys.executable, '-m', 'uvicorn', 'api.main:app', '--host', '127.0.0.1', '--port', '8000',
                                           '--no-access-log'], cwd=RACINE, env=env)
    # sans `npm run` : il passe par cmd, qui coupe un chemin contenant « & »
    lancer_ui = lambda: subprocess.Popen([node, str(UI / 'node_modules' / 'vite' / 'bin' / 'vite.js'), '--host', '127.0.0.1'], cwd=UI, env=env)
    api = ui = None
    try:
        if notre_api():
            print("L'API tourne déjà : elle est réutilisée.")
        elif occupe(8000):
            sys.exit('Le port 8000 est pris par un autre programme : le fermer, puis relancer.')
        else:
            api = lancer_api()
            if not attendre(notre_api, api, 90):
                sys.exit("L'API n'a pas démarré : lire le message d'erreur ci-dessus.")
        if notre_page():
            print("L'interface tourne déjà : elle est réutilisée.")
        elif occupe(5173):
            sys.exit('Le port 5173 est pris par un autre programme : le fermer, puis relancer.')
        else:
            ui = lancer_ui()
            if not attendre(notre_page, ui, 60):
                sys.exit("L'interface n'a pas démarré : lire le message d'erreur ci-dessus.")
        print('\nAYN² Care est prêt : http://localhost:5173   (Ctrl + C pour arrêter)\n')
        if '--sans-navigateur' not in sys.argv:
            webbrowser.open('http://localhost:5173')
        relances, avant = [], code()
        while api or ui:
            time.sleep(1)
            if ui and ui.poll() is not None:
                sys.exit("L'interface s'est arrêtée.")
            if api and api.poll() is not None:
                relances = [t for t in relances if time.time() - t < 60] + [time.time()]
                if len(relances) > 5:
                    sys.exit("L'API s'arrête sans cesse : lire le message d'erreur ci-dessus.")
                print("L'API s'est arrêtée : relance.")
                api = lancer_api()
            maintenant = code()
            if api and maintenant != avant:
                time.sleep(1)                                   # une fusion écrit plusieurs fichiers : on attend qu'elle soit finie
                if code() != maintenant:
                    continue
                if valide([f for f, d in maintenant.items() if avant.get(f) != d]):
                    print("Code modifié : relance de l'API.")
                    arreter(api)
                    api = lancer_api()
                avant = maintenant
    except KeyboardInterrupt:
        print('Arrêt.')
    finally:
        arreter(ui)
        arreter(api)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
