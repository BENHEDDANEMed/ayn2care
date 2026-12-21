"""B5 : API AYN² Care (FastAPI, REST + WebSocket), routes de la conception §7.4.

Lancer : uvicorn api.main:app --port 8000      puis ouvrir http://localhost:8000/docs

| Méthode | Route                          | Rôle |
|---------|--------------------------------|------|
| POST    | /v1/analyses                   | Envoyer une vidéo (ou un squelette .npz) -> analysis_id |
| GET     | /v1/analyses                   | Liste des analyses |
| GET     | /v1/analyses/{id}              | État et verdict |
| GET     | /v1/analyses/{id}/timeline     | Courbe P(classe) par fenêtre, événements |
| GET     | /v1/analyses/{id}/squelette    | Points du squelette, pour le dessiner sans la vidéo |
| GET     | /v1/events?verdict=&statut=    | Événements (atlas des erreurs : verdict=fausse_alarme) |
| POST    | /v1/events/{id}/ack            | « J'y vais » : arrête l'escalade |
| POST    | /v1/events/{id}/feedback       | Vraie chute / fausse alarme / autre |
| GET     | /v1/settings                   | Réglages en vigueur |
| PUT     | /v1/settings/alarm-budget      | Budget de fausses alarmes -> seuil |
| GET,PUT | /v1/zones?chambre=             | Lit, sol... dessinés pour une chambre |
| POST, GET | /v1/surveillance, et /fin | Caméras des chambres, simulées, suivies en même temps |
| POST    | /v1/direct, puis /v1/direct/{id}/image?t= et /fin | Détection en direct, une image JPEG à la fois |
| POST    | /v1/apercu                     | Vidéo illisible par le navigateur -> MP4, rien n'est gardé |
| WS      | /v1/ws/alerts                  | Flux : alerte, escalade, accusé |
| GET     | /health, /v1/model             | Santé ; version et empreinte du modèle |

Accès (B8) : avec la variable `AYN2_CLE`, toutes les routes sauf /health et la documentation exigent l'en-tête `X-Cle-API`.
Sans elle, seule la machine locale est acceptée. Pas de comptes ni de rôles. La vidéo envoyée est effacée dès que le squelette
est extrait (EF5) : on ne garde que le squelette `.npz`.
"""
import asyncio
import hmac
import io
import json
import logging
import os
import pathlib
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Literal, Optional
from urllib.parse import urlsplit

import numpy as np
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, FiniteFloat, model_validator
from starlette.background import BackgroundTask

from api.store import Store
from src.decision.decider import Reglages
from src.decision.surface import adapter, relation
from src.model.vivant import ModeleVivant
from src.pipeline import CLASSES, MODELE, analyser, analyser_squelette, charger_detecteur

RACINE = pathlib.Path(__file__).resolve().parents[1]
VIDEOS = {'.mp4', '.avi', '.mov', '.mkv'}
TAILLE_MAX = 300 * 1024 * 1024          # 300 Mo par envoi
DELAI_ESCALADE_S = 60.0                 # EF4 : sans accusé en 60 s, l'alerte est escaladée
TABLE_BUDGET = RACINE / 'models' / 'budget_seuils.json'
PUBLIC = {'/health', '/docs', '/redoc', '/openapi.json'}                 # aucune donnée de résident sur ces routes
LOCAUX = {'127.0.0.1', '::1', 'testclient'}                              # 'testclient' : client de test de FastAPI
CLE_MIN = 16
IMAGE_MAX, PIXELS_MAX = 2 * 1024 * 1024, 1920 * 1920            # une image du direct
SILENCE_S = 10.0                        # séance en direct sans nouvelle image (onglet fermé) : enregistrée et fermée
journal = logging.getLogger('ayn2care')


class SqueletteInvalide(ValueError):
    """Message écrit par nous : il peut être montré au client."""


def origine_locale(origine):
    """En-tête Origin d'un navigateur. CORS n'arrête ni un WebSocket ni un POST simple venus d'un autre site."""
    if origine is None:                                         # client hors navigateur
        return True
    try:
        return urlsplit(origine).hostname in {'localhost', '127.0.0.1', '::1'}
    except ValueError:
        return False


class Accuse(BaseModel):
    par: str = Field('soignant', max_length=80)


class Qualification(BaseModel):
    verdict: Literal['vraie_chute', 'fausse_alarme', 'autre']
    commentaire: Optional[str] = Field(None, max_length=500)


class Chambres(BaseModel):
    videos: list[str] = Field(default_factory=list, max_length=12)


class Direct(BaseModel):
    chambre: Optional[str] = Field(None, max_length=80)
    titre: Optional[str] = Field(None, max_length=80)


class Budget(BaseModel):
    fausses_alarmes_par_jour: float = Field(gt=0, le=100, description='Par caméra et par jour')


class Surface(BaseModel):
    classe: Literal['lit', 'canape', 'chaise', 'fauteuil_roulant', 'sol']
    polygone: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=3, max_length=20)


class Zones(BaseModel):
    """Format `scene.json` (docs/EVALUATION_V2.md §4) : polygones en pixels d'une image w x h."""
    w: int = Field(gt=0, le=10000)
    h: int = Field(gt=0, le=10000)
    surfaces: list[Surface] = Field(max_length=12)
    analyse_id: Optional[str] = Field(None, description='Analyse sur laquelle on a dessiné : sa description est recalculée')

    @model_validator(mode='after')
    def dans_l_image(self):
        if any(not (0 <= x <= self.w and 0 <= y <= self.h) for s in self.surfaces for x, y in s.polygone):
            raise ValueError("un point est hors de l'image")
        return self


def seuil_pour_budget(budget_jour, table):
    """Table [{seuil, fa_par_heure, rappel}] (mesurée hors-pli) -> la ligne au meilleur rappel qui tient le budget.
    Si aucune ne le tient : la ligne au moins de fausses alarmes, signalée comme hors budget."""
    ok = [l for l in table if l['fa_par_heure'] * 24 <= budget_jour]
    if ok:
        return max(ok, key=lambda l: (l['rappel'], l['seuil'])), True
    return min(table, key=lambda l: (l['fa_par_heure'], -l['seuil'])), False


def create_app(dossier=None, horloge=time.time, detecteur=None, tracker=None, table_budget=TABLE_BUDGET, boucle=True, cle=None,
               modele=MODELE):
    """`horloge`, `detecteur` et `boucle` se remplacent dans les tests (horloge simulée pour l'escalade)."""
    cle = os.environ.get('AYN2_CLE', '') if cle is None else cle
    if cle and len(cle) < CLE_MIN:
        raise ValueError(f'AYN2_CLE trop courte : {CLE_MIN} caractères au moins')

    def autorise(demande):
        """Requête HTTP ou WebSocket. Sans clé configurée : machine locale seulement, et aucune page d'un autre site."""
        if cle:
            return hmac.compare_digest(demande.headers.get('x-cle-api', '').encode(), cle.encode())
        return demande.client is not None and demande.client.host in LOCAUX and origine_locale(demande.headers.get('origin'))

    dossier = pathlib.Path(dossier or os.environ.get('AYN2_DATA', RACINE / 'data' / 'api'))
    (dossier / 'squelettes').mkdir(parents=True, exist_ok=True)
    (dossier / 'tmp').mkdir(exist_ok=True)
    store = Store(dossier / 'ayn2care.db')
    vivant = None if detecteur else ModeleVivant(modele, charger_detecteur)
    direct = dict(id=None, seance=None, vu=0.0, tracker=tracker)
    chambres = dict(cameras=[], ids={}, arret=threading.Event(), fil=None)      # surveillance simulée de la clinique
    verrou_chambres = threading.Lock()
    verrou_direct = threading.Lock()                            # une image à la fois : le suivi garde un état
    fil_direct = ThreadPoolExecutor(1, 'direct')                # toujours le même fil : PyTorch recrée ses propres fils pour chaque nouvel appelant (104 ms par image au lieu de 175)

    def en_service():
        return detecteur or vivant.actuel()                     # relit models/model.onnx s'il a changé

    table_budget = pathlib.Path(table_budget)

    def verifier_escalades():
        return store.escalader(DELAI_ESCALADE_S, horloge())

    @asynccontextmanager
    async def vie(app):
        # au démarrage du serveur, pas à l'import : un test ou un script qui importe api.main
        # pendant que l'API tourne ne doit pas effacer la vidéo d'une analyse en cours
        for reste in (dossier / 'tmp').iterdir():               # arrêt brutal pendant une analyse : aucune vidéo ne doit rester
            reste.unlink()
        store.interrompre()

        async def surveiller():
            while True:
                try:
                    verifier_escalades()
                    if direct['id'] and horloge() - direct['vu'] > SILENCE_S:
                        await run_in_threadpool(fermer_direct, None, True)
                except Exception:                               # une base occupée ne doit pas arrêter l'escalade pour toujours
                    journal.exception('escalade')
                await asyncio.sleep(1)
        tache = asyncio.create_task(surveiller()) if boucle else None
        yield
        if tache:
            tache.cancel()
        arreter_surveillance()
        fermer_direct()
        fil_direct.shutdown(wait=False)

    app = FastAPI(title='AYN² Care API', version='0.1.0', lifespan=vie,
                  description='Détection de chute sur squelettes. Moteur de démonstration tant que models/model.onnx est absent.')

    @app.middleware('http')                                     # ajouté avant CORS : les refus gardent les en-têtes CORS
    async def controler_acces(requete, suite):
        if requete.method != 'OPTIONS' and requete.url.path not in PUBLIC and not autorise(requete):
            return JSONResponse({'detail': "clé d'accès absente ou incorrecte" if cle else
                                 "accès réservé à la machine locale : définir AYN2_CLE sur le serveur"}, status_code=401)
        return await suite(requete)

    @app.exception_handler(RequestValidationError)
    async def requete_invalide(requete, ex):
        """Sans la valeur reçue : NaN ou un texte mal formé ne s'écrit pas en JSON et donnait une erreur 500."""
        return JSONResponse({'detail': [{k: e[k] for k in ('type', 'loc', 'msg')} for e in ex.errors()]}, status_code=422)

    app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
                       allow_methods=['*'], allow_headers=['*'])
    app.state.store, app.state.verifier_escalades = store, verifier_escalades

    def reglages():
        """Seuil du budget choisi, sinon celui livré avec le modèle (model.json), sinon 0,5."""
        s = store.reglage('seuil') or (vivant and vivant.fiche.get('seuil')) or Reglages().seuil
        return replace(Reglages(), seuil=float(s))

    def etat_alerte(e):
        if e['alerte_le'] is None:
            return None
        if e['ack_le'] is not None:
            return 'acquittee'
        return 'escaladee' if e['escalade_le'] is not None else 'en_attente'

    def vue(e):
        """Événement tel que l'interface le reçoit."""
        return dict(id=e['id'], analyse_id=e['analyse_id'], statut=e['statut'], raison=e['raison'],
                    debut_s=e['debut_s'], fin_s=e['fin_s'], t_alerte_s=e['t_alerte_s'], confiance=e['confiance'],
                    alerte=etat_alerte(e), alerte_le=e['alerte_le'], ack_le=e['ack_le'], ack_par=e['ack_par'],
                    escalade_le=e['escalade_le'], verdict_soignant=e['verdict_soignant'], commentaire=e['commentaire'],
                    chambre=e['chambre'], titre=e['titre'],
                    surface=json.loads(e['surface']) if e['surface'] else None)

    def trouver(id_):
        a = store.analyse(id_)
        if a is None:
            raise HTTPException(404, 'analyse inconnue')
        return a

    def lancer(id_, chemin, est_video):
        """Tourne après la réponse (BackgroundTasks). Le fichier reçu est effacé quoi qu'il arrive."""
        try:
            det = en_service()
            R = reglages()                                       # lu une fois : c'est ce seuil qui a servi, même s'il change ensuite
            chambre = store.analyse(id_)['chambre']
            zones = store.zones(chambre) if chambre else None
            if est_video:
                res, brut = analyser(chemin, tracker, det, R, zones)
                np.savez_compressed(dossier / 'squelettes' / f'{id_}.npz', sk=brut['sk'], idx=brut['idx'],
                                    fps=brut['fps'], size=brut['size'])
            else:
                with np.load(chemin, allow_pickle=False) as z:
                    sk, fps = z['sk'], float(z['fps'])
                    size = tuple(int(v) for v in z['size']) if 'size' in z.files else None
                if sk.ndim != 3 or sk.shape[1:] != (17, 3) or not fps > 0:
                    raise SqueletteInvalide(f'squelette attendu (N, 17, 3) avec fps > 0, reçu {sk.shape} à {fps} img/s')
                res = analyser_squelette(sk, fps, size, det, R, zones)
                os.replace(chemin, dossier / 'squelettes' / f'{id_}.npz')
            res['seuil_analyse'] = R.seuil
            store.terminer(id_, res, horloge())
        except ModuleNotFoundError as ex:
            store.echec(id_, f'module manquant pour lire une vidéo : {ex.name} (installer ultralytics et imageio)')
        except SqueletteInvalide as ex:
            store.echec(id_, str(ex))
        except Exception as ex:                                  # détail dans le journal : il contient des chemins du serveur
            journal.exception('analyse %s', id_)
            store.echec(id_, f'analyse impossible : fichier illisible ou corrompu ({type(ex).__name__})')
        finally:
            pathlib.Path(chemin).unlink(missing_ok=True)         # un squelette accepté a déjà été déplacé

    @app.get('/health')
    def sante():
        det = en_service()
        return dict(etat='ok', modele=det.version, demo=det.version == 'demo',
                    modele_nom=vivant and vivant.fiche.get('nom'), modele_erreur=vivant and vivant.erreur)

    @app.get('/v1/model')
    def modele():
        det = en_service()
        return dict(version=det.version, sha256=det.sha256, demo=det.version == 'demo', classes=CLASSES,
                    seuil=reglages().seuil, entree='skeleton (B, 32, 17, 3)', sortie='logits (B, 6) -> softmax')

    async def recevoir(fichier, chemin):
        taille = 0
        with open(chemin, 'wb') as f:
            while bloc := await fichier.read(1 << 20):
                taille += len(bloc)
                if taille > TAILLE_MAX:
                    f.close()
                    chemin.unlink()
                    raise HTTPException(413, 'fichier trop gros (300 Mo au plus)')
                f.write(bloc)
        if not taille:
            chemin.unlink()
            raise HTTPException(422, 'fichier vide (0 octet) : copier à nouveau la vidéo')

    @app.post('/v1/analyses', status_code=202)
    async def envoyer(taches: BackgroundTasks, fichier: UploadFile = File(...),
                      chambre: Optional[str] = Form(None, max_length=80), titre: Optional[str] = Form(None, max_length=80)):
        ext = pathlib.Path(fichier.filename or '').suffix.lower()
        if ext not in VIDEOS | {'.npz'}:
            raise HTTPException(415, f'format refusé ({ext or "sans extension"}) : vidéo {sorted(VIDEOS)} ou squelette .npz')
        id_ = uuid.uuid4().hex[:12]
        chemin = dossier / 'tmp' / f'{id_}{ext}'
        await recevoir(fichier, chemin)
        store.nouvelle_analyse(id_, ext.lstrip('.'), horloge(), (chambre or '').strip() or None, (titre or '').strip() or None)
        taches.add_task(lancer, id_, chemin, ext in VIDEOS)
        return dict(analysis_id=id_, etat='en_cours')

    @app.get('/v1/analyses')
    def lister():
        return store.analyses()

    @app.get('/v1/analyses/{id_}')
    def etat(id_: str):
        a = trouver(id_)
        r = a['resultat'] or {}
        return dict(analysis_id=id_, etat=a['etat'], erreur=a['erreur'], source=a['source'],
                    chambre=a['chambre'], titre=a['titre'],
                    duree_s=r.get('duree_s'), couverture_squelette=r.get('couverture_squelette'), complete_s=r.get('complete_s'), n_personnes=r.get('n_personnes'),
                    **(r.get('resume') or {}), modele=r.get('modele'))

    @app.get('/v1/analyses/{id_}/timeline')
    def chronologie(id_: str):
        a = trouver(id_)
        if a['etat'] != 'termine':
            raise HTTPException(409, f"analyse {a['etat']}" + (f" : {a['erreur']}" if a['erreur'] else ''))
        r = a['resultat']
        return dict(analysis_id=id_, duree_s=r['duree_s'], fps=r['fps'], classes=CLASSES, seuil=reglages().seuil,
                    seuil_analyse=r.get('seuil_analyse'),        # nul pour une analyse antérieure à cet ajout
                    zones=r.get('zones'),                        # celles qui ont servi à cette analyse
                    courbe=r['courbe'], evenements=[vue(e) for e in store.evenements(analyse_id=id_)])

    @app.get('/v1/analyses/{id_}/squelette')
    def squelette(id_: str):
        """Points (N, 17, 3) : x, y en pixels et confiance ; null si le point est absent. `video` : enregistrement du projet à montrer dessous."""
        a = trouver(id_)
        if a['etat'] != 'termine':
            raise HTTPException(409, f"analyse {a['etat']}")
        chemin = dossier / 'squelettes' / f'{id_}.npz'
        if not chemin.exists():
            raise HTTPException(404, 'squelette introuvable')
        with np.load(chemin, allow_pickle=False) as z:
            sk, fps = z['sk'].astype(float).round(1), float(z['fps'])
            size = [int(v) for v in z['size']] if 'size' in z.files else None
        from src.pipeline import mesures
        from src.surveillance import enregistrement
        return dict(fps=fps, size=size, video=enregistrement(sk, fps), mesures=mesures(sk, fps, reglages()), points=np.where(np.isfinite(sk), sk.astype(object), None).tolist())

    @app.get('/v1/events')
    def evenements(verdict: Optional[Literal['vraie_chute', 'fausse_alarme', 'autre']] = None,
                   statut: Optional[Literal['confirme', 'annule']] = None,
                   alerte: Optional[Literal['en_attente', 'escaladee', 'acquittee']] = None):
        ev = [vue(e) for e in store.evenements(statut=statut, verdict=verdict)]
        return [e for e in ev if alerte is None or e['alerte'] == alerte]

    def evenement(id_):
        e = store.evenement(id_) if 0 < id_ < 2 ** 63 else None     # au-delà, SQLite ne sait pas lire l'entier
        if e is None:
            raise HTTPException(404, 'événement inconnu')
        return e

    @app.post('/v1/events/{id_}/ack')
    def accuser(id_: int, corps: Accuse = Accuse()):
        if evenement(id_)['alerte_le'] is None:
            raise HTTPException(409, "cet événement n'a pas donné d'alerte (annulé par le second regard)")
        store.accuser(id_, corps.par, horloge())
        return vue(store.evenement(id_))

    @app.post('/v1/events/{id_}/feedback')
    def qualifier(id_: int, corps: Qualification):
        evenement(id_)
        store.qualifier(id_, corps.verdict, corps.commentaire)
        return vue(store.evenement(id_))

    @app.get('/v1/settings')
    def lire_reglages():
        return dict(seuil=reglages().seuil, fausses_alarmes_par_jour=store.reglage('budget'),
                    source_seuil=store.reglage('source_seuil', 'défaut (0,5)'), delai_escalade_s=DELAI_ESCALADE_S)

    @app.put('/v1/settings/alarm-budget')
    def regler_budget(corps: Budget):
        store.regler('budget', corps.fausses_alarmes_par_jour)
        if not table_budget.exists():
            store.regler('source_seuil', 'défaut (0,5) : table budget -> seuil absente, à produire avec B1 sur les données réelles')
        else:
            ligne, tenu = seuil_pour_budget(corps.fausses_alarmes_par_jour, json.loads(table_budget.read_text('utf-8')))
            store.regler('seuil', ligne['seuil'])
            store.regler('source_seuil', f"{table_budget.name} : rappel {ligne['rappel']:.0%}, "
                                         f"{ligne['fa_par_heure'] * 24:.1f} fausses alarmes/jour"
                                         + ('' if tenu else ' (budget impossible à tenir : seuil le plus strict)'))
        return lire_reglages()

    def fermer_direct(id_=None, silencieuse=False):
        """Enregistre la séance comme une analyse : elle se revoit ensuite dans le lecteur, sans la vidéo."""
        with verrou_direct:
            d, seance = direct['id'], direct['seance']
            if d is None or (id_ is not None and id_ != d) or (silencieuse and horloge() - direct['vu'] <= SILENCE_S):
                return
            direct.update(id=None, seance=None)
            enregistrer_seance(d, seance)

    def enregistrer_seance(d, seance):
        try:
            res, sk, nouveaux = seance.terminer()
            res['seuil_analyse'] = seance.R.seuil
            np.savez_compressed(dossier / 'squelettes' / f'{d}.npz', sk=sk, idx=np.arange(len(sk)), fps=res['fps'],
                                **(dict(size=seance.size) if seance.size else {}))
            for e in nouveaux:
                store.ajouter_evenement(d, e, horloge())
            store.cloturer(d, res)
            return nouveaux
        except Exception as ex:
            journal.exception('direct %s', d)
            store.echec(d, f'séance non enregistrée ({type(ex).__name__})')
        return []

    def suivre_chambres(cameras, ids, arret):
        """Toutes les chambres avancent sur la même horloge ; une alerte est enregistrée dès qu'elle est décidée."""
        depart = time.perf_counter()
        while not arret.is_set() and not all(c.fini for c in cameras):
            for c in cameras:
                if c.fini:
                    continue
                try:
                    for e in c.avancer(time.perf_counter() - depart):
                        store.ajouter_evenement(ids[c.chambre], e, horloge())
                except Exception:                               # une caméra en panne n'arrête pas les autres
                    journal.exception('chambre %s', c.chambre)
                    c.fini = True
                if c.fini:
                    c.conclure(enregistrer_seance(ids[c.chambre], c.seance))
            arret.wait(.04)
        for c in cameras:
            if not c.fini:
                c.fini = True
                c.conclure(enregistrer_seance(ids[c.chambre], c.seance))

    def arreter_surveillance():
        with verrou_chambres:
            chambres['arret'].set()
            if chambres['fil']:
                chambres['fil'].join(10)

    @app.post('/v1/surveillance', status_code=201)
    def demarrer_surveillance(corps: Chambres = Chambres()):
        """Une vidéo par chambre (`videos` : identifiants, 12 au plus), rejouée à vitesse réelle. Relancer recommence depuis le début."""
        from src.surveillance import ouvrir
        arreter_surveillance()
        with verrou_chambres:
            try:
                cameras = ouvrir(corps.videos, en_service(), reglages(), store.zones)
            except FileNotFoundError as ex:
                raise HTTPException(503, 'enregistrements absents de ce poste (data/processed/skeletons)') from ex
            ids = {c.chambre: uuid.uuid4().hex[:12] for c in cameras}
            for c, id_ in ids.items():
                store.nouvelle_analyse(id_, 'direct', horloge(), c, f'Caméra, chambre {c}')
            arret = threading.Event()
            fil = threading.Thread(target=suivre_chambres, args=(cameras, ids, arret), daemon=True, name='surveillance')
            chambres.update(cameras=cameras, ids=ids, arret=arret, fil=fil)
            fil.start()
        return etat_surveillance()

    @app.get('/v1/surveillance')
    def etat_surveillance():
        return dict(active=any(not c.fini for c in chambres['cameras']),
                    chambres=[dict(chambre=c.chambre, analysis_id=chambres['ids'][c.chambre], fini=c.fini, video=c.video, image=c.image, test=c.test, mouvement=c.mouvement, alerte=c.alerte, **(c.vue or dict(t=0, size=None, pret=False, personnes=[])))
                              for c in chambres['cameras']])

    @app.get('/v1/videos')
    def videos():
        """Vidéos que l'on peut choisir pour une chambre ; `image` : la vidéo filmée est sur ce poste, sinon le squelette seul."""
        from src.surveillance import catalogue, par_defaut
        liste = catalogue()
        return dict(videos=liste, defaut=par_defaut(liste))

    @app.get('/v1/videos/{video}')
    def video(video: str):
        from src.surveillance import VIDEOS as dossier_videos
        from src.surveillance import catalogue
        if not any(v['id'] == video and v['image'] for v in catalogue()):      # liste fermée : aucun chemin ne vient de l'utilisateur
            raise HTTPException(404, 'vidéo absente de ce poste')
        return FileResponse(dossier_videos / f'{video}.mp4', media_type='video/mp4')

    @app.post('/v1/surveillance/fin')
    def finir_surveillance():
        arreter_surveillance()
        return etat_surveillance()

    @app.post('/v1/direct', status_code=201)
    async def ouvrir_direct(corps: Direct = Direct()):
        """Une seule séance à la fois (un processeur). Une séance muette depuis 10 s laisse sa place."""
        return await asyncio.get_running_loop().run_in_executor(fil_direct, ouvrir_seance, corps)

    def ouvrir_seance(corps):
        fermer_direct(None, True)
        with verrou_direct:
            if direct['id']:
                raise HTTPException(409, 'une détection en direct est déjà ouverte : fermez-la, ou attendez 10 secondes')
            if direct['tracker'] is None:
                try:
                    from src.preprocess.pose import PoseTracker
                    suivi = PoseTracker()
                    suivi.step(np.zeros((480, 640, 3), np.uint8))           # la première image est lente : faite avant la séance
                    direct['tracker'] = suivi
                except ModuleNotFoundError as ex:
                    raise HTTPException(503, f'module manquant pour la caméra : {ex.name} (installer requirements.txt)') from ex
            from src.direct import Seance
            chambre = (corps.chambre or '').strip() or None
            id_ = uuid.uuid4().hex[:12]
            seance = Seance(direct['tracker'], en_service(), reglages(), store.zones(chambre) if chambre else None)
            store.nouvelle_analyse(id_, 'direct', horloge(), chambre, (corps.titre or '').strip() or 'Détection en direct')
            direct.update(id=id_, seance=seance, vu=horloge())
        return dict(analysis_id=id_, seuil=seance.R.seuil, classes=CLASSES)

    def traiter_image(id_, t, octets):
        from PIL import Image

        from src.direct import DUREE_MAX_S
        try:
            im = Image.open(io.BytesIO(octets), formats=['JPEG'])
            if im.width * im.height > PIXELS_MAX:               # lu dans l'en-tête, avant de décompresser
                raise ValueError('image trop grande')
            bgr = np.asarray(im.convert('RGB'))[..., ::-1]
        except Exception as ex:
            raise HTTPException(415, 'image JPEG attendue, 1920 x 1920 au plus') from ex
        with verrou_direct:
            if direct['id'] != id_:
                raise HTTPException(410, 'séance terminée')
            debut = time.perf_counter()
            try:
                r, nouveaux = direct['seance'].image(t, bgr)
            except ValueError as ex:
                raise HTTPException(409, str(ex)) from ex
            direct['vu'] = horloge()
            for e in nouveaux:
                store.ajouter_evenement(id_, e, horloge())
        r.update(ms=round(1000 * (time.perf_counter() - debut)), fini=t >= DUREE_MAX_S,
                 evenements=[{k: e[k] for k in ('statut', 'raison', 'debut_s', 't_alerte_s', 'confiance', 'surface')} for e in nouveaux])
        return r

    @app.post('/v1/direct/{id_}/image')
    async def image_direct(id_: str, requete: Request, t: FiniteFloat = Query(ge=0, le=660)):
        """L'interface envoie l'image suivante quand elle a reçu cette réponse : aucune file d'attente ne se forme."""
        octets = b''
        async for bloc in requete.stream():
            octets += bloc
            if len(octets) > IMAGE_MAX:
                raise HTTPException(413, 'image trop grosse (2 Mo au plus)')
        return await asyncio.get_running_loop().run_in_executor(fil_direct, traiter_image, id_, t, octets)

    @app.post('/v1/direct/{id_}/fin')
    def finir_direct(id_: str):
        trouver(id_)
        fermer_direct(id_)
        return etat(id_)

    @app.post('/v1/apercu')
    async def apercu(fichier: UploadFile = File(...)):
        """Beaucoup d'AVI ne se lisent pas dans un navigateur. On renvoie un MP4, puis les deux fichiers sont effacés."""
        ext = pathlib.Path(fichier.filename or '').suffix.lower()
        if ext not in VIDEOS:
            raise HTTPException(415, 'vidéo attendue')
        id_ = uuid.uuid4().hex[:12]
        source, sortie = dossier / 'tmp' / f'{id_}{ext}', dossier / 'tmp' / f'{id_}_apercu.mp4'

        def effacer():
            for f in (source, sortie):
                f.unlink(missing_ok=True)
        try:
            await recevoir(fichier, source)
            from imageio_ffmpeg import get_ffmpeg_exe
            r = await run_in_threadpool(subprocess.run, [
                get_ffmpeg_exe(), '-v', 'error', '-nostdin', '-y', '-i', str(source), '-an', '-c:v', 'libx264', '-preset', 'veryfast',
                '-pix_fmt', 'yuv420p', '-vf', "scale=w='trunc(min(960,iw)/2)*2':h=-2", '-movflags', '+faststart', str(sortie)],
                capture_output=True, timeout=300)
            if r.returncode or not sortie.exists():
                raise HTTPException(422, 'vidéo illisible')
        except (ModuleNotFoundError, subprocess.TimeoutExpired) as ex:
            effacer()
            raise HTTPException(503, 'conversion impossible sur ce serveur') from ex
        except BaseException:
            effacer()
            raise
        return FileResponse(sortie, media_type='video/mp4', background=BackgroundTask(effacer))

    def nom_chambre(chambre: str = Query(min_length=1, max_length=80)):
        if not chambre.strip():
            raise HTTPException(422, 'chambre vide')
        return chambre.strip()                                  # comme à l'envoi d'une analyse

    @app.get('/v1/zones')
    def lire_zones(chambre: str = Depends(nom_chambre)):
        return dict(chambre=chambre, **(store.zones(chambre) or dict(w=None, h=None, surfaces=[], maj_le=None)))

    @app.put('/v1/zones')
    def dessiner_zones(corps: Zones, chambre: str = Depends(nom_chambre)):
        """Vaut pour les prochaines analyses de la chambre, et pour celle sur laquelle on a dessiné. Les autres analyses passées
        gardent leur description : le lit a pu être déplacé depuis."""
        zones, id_ = corps.model_dump(exclude={'analyse_id'}), corps.analyse_id
        if id_ is not None:
            a = trouver(id_)
            if a['chambre'] != chambre or a['etat'] != 'termine':
                raise HTTPException(409, "cette analyse n'est pas une analyse terminée de cette chambre")
            with np.load(dossier / 'squelettes' / f'{id_}.npz', allow_pickle=False) as z:
                sk, fps, size = z['sk'], float(z['fps']), [int(v) for v in z['size']] if 'size' in z.files else None
            if size is not None and size != [corps.w, corps.h]:
                raise HTTPException(409, "la taille de l'image ne correspond pas à cette analyse")
            surfaces = adapter(zones, size)
            store.decrire(id_, surfaces, {e['id']: surfaces and relation(sk, fps, surfaces, e['debut_s'], e['fin_s'])
                                          for e in store.evenements(analyse_id=id_) if e['montre'] != 0})
        store.regler_zones(chambre, zones, horloge())
        return lire_zones(chambre)

    @app.websocket('/v1/ws/alerts')
    async def flux(ws: WebSocket):
        """À la connexion : les alertes encore ouvertes. Ensuite : chaque alerte, escalade ou accusé, dès qu'il arrive."""
        if not autorise(ws):
            await ws.close(code=1008)                           # 1008 : refus pour raison de sécurité
            return
        await ws.accept()
        dernier = store.derniere_notification()
        ouvertes = [vue(e) for e in store.evenements(statut='confirme') if etat_alerte(e) in ('en_attente', 'escaladee')]
        await ws.send_json(dict(type='bonjour', alertes_ouvertes=ouvertes))
        lecture = asyncio.create_task(ws.receive())             # sans lecture, la fermeture par le client passe inaperçue
        try:
            while True:
                for n in store.notifications(dernier):
                    dernier = n['id']
                    await ws.send_json(dict(type=n['type'], evenement=vue(store.evenement(n['evenement_id']))))
                await asyncio.wait({lecture}, timeout=0.5)
                if lecture.done():
                    if lecture.result()['type'] == 'websocket.disconnect':
                        return
                    lecture = asyncio.create_task(ws.receive())
        except WebSocketDisconnect:
            pass
        finally:
            lecture.cancel()

    return app


app = create_app()
