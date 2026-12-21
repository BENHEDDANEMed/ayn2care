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
| WS      | /v1/ws/alerts                  | Flux : alerte, escalade, accusé |
| GET     | /health, /v1/model             | Santé ; version et empreinte du modèle |

Accès (B8) : avec la variable `AYN2_CLE`, toutes les routes sauf /health et la documentation exigent l'en-tête `X-Cle-API`.
Sans elle, seule la machine locale est acceptée. Pas de comptes ni de rôles. La vidéo envoyée est effacée dès que le squelette
est extrait (EF5) : on ne garde que le squelette `.npz`.
"""
import asyncio
import hmac
import json
import logging
import os
import pathlib
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Literal, Optional
from urllib.parse import urlsplit

import numpy as np
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, FiniteFloat, model_validator

from api.store import Store
from src.decision.decider import Reglages
from src.decision.surface import adapter, relation
from src.pipeline import CLASSES, analyser, analyser_squelette, charger_detecteur

RACINE = pathlib.Path(__file__).resolve().parents[1]
VIDEOS = {'.mp4', '.avi', '.mov', '.mkv'}
TAILLE_MAX = 300 * 1024 * 1024          # 300 Mo par envoi
DELAI_ESCALADE_S = 60.0                 # EF4 : sans accusé en 60 s, l'alerte est escaladée
TABLE_BUDGET = RACINE / 'models' / 'budget_seuils.json'
PUBLIC = {'/health', '/docs', '/redoc', '/openapi.json'}                 # aucune donnée de résident sur ces routes
LOCAUX = {'127.0.0.1', '::1', 'testclient'}                              # 'testclient' : client de test de FastAPI
CLE_MIN = 16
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


def create_app(dossier=None, horloge=time.time, detecteur=None, tracker=None, table_budget=TABLE_BUDGET, boucle=True, cle=None):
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
    det = detecteur or charger_detecteur()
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
                except Exception:                               # une base occupée ne doit pas arrêter l'escalade pour toujours
                    journal.exception('escalade')
                await asyncio.sleep(1)
        tache = asyncio.create_task(surveiller()) if boucle else None
        yield
        if tache:
            tache.cancel()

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
        return replace(Reglages(), seuil=float(store.reglage('seuil', Reglages().seuil)))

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
        return dict(etat='ok', modele=det.version, demo=det.version == 'demo')

    @app.get('/v1/model')
    def modele():
        return dict(version=det.version, sha256=det.sha256, demo=det.version == 'demo', classes=CLASSES,
                    seuil=reglages().seuil, entree='skeleton (B, 32, 17, 3)', sortie='logits (B, 6) -> softmax')

    @app.post('/v1/analyses', status_code=202)
    async def envoyer(taches: BackgroundTasks, fichier: UploadFile = File(...),
                      chambre: Optional[str] = Form(None, max_length=80), titre: Optional[str] = Form(None, max_length=80)):
        ext = pathlib.Path(fichier.filename or '').suffix.lower()
        if ext not in VIDEOS | {'.npz'}:
            raise HTTPException(415, f'format refusé ({ext or "sans extension"}) : vidéo {sorted(VIDEOS)} ou squelette .npz')
        id_ = uuid.uuid4().hex[:12]
        chemin, taille = dossier / 'tmp' / f'{id_}{ext}', 0
        with open(chemin, 'wb') as f:
            while bloc := await fichier.read(1 << 20):
                taille += len(bloc)
                if taille > TAILLE_MAX:
                    f.close()
                    chemin.unlink()
                    raise HTTPException(413, 'fichier trop gros (300 Mo au plus)')
                f.write(bloc)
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
        """Points (N, 17, 3) : x, y en pixels et confiance ; null si le point est absent."""
        a = trouver(id_)
        if a['etat'] != 'termine':
            raise HTTPException(409, f"analyse {a['etat']}")
        chemin = dossier / 'squelettes' / f'{id_}.npz'
        if not chemin.exists():
            raise HTTPException(404, 'squelette introuvable')
        with np.load(chemin, allow_pickle=False) as z:
            sk, fps = z['sk'].astype(float).round(1), float(z['fps'])
            size = [int(v) for v in z['size']] if 'size' in z.files else None
        return dict(fps=fps, size=size, points=np.where(np.isfinite(sk), sk.astype(object), None).tolist())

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
