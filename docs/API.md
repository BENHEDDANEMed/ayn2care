# API AYN² Care (B5)

FastAPI, REST + WebSocket, routes de la conception §7.4. Code : `api/main.py` (routes), `api/store.py` (SQLite),
`src/pipeline.py` (chaîne complète). Tests : `python tests/test_api.py` (horloge simulée).

## Lancer

```powershell
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt -r api/requirements.txt
.venv\Scripts\python -m uvicorn api.main:app --port 8000
```

Documentation interactive : http://localhost:8000/docs. Données : `data/api/` (variable `AYN2_DATA`), non versionné.

## Moteur de démonstration

Sans `models/model.onnx`, l'API utilise `DetecteurDemo` : une règle simple (vitesse de descente du bassin), **sans
apprentissage**. Elle sert à construire l'interface. `/health` et chaque résultat l'indiquent (`"demo": true`,
`modele.version = "demo"`). Dès que le fichier est copié dans `models/`, le vrai modèle est chargé au démarrage et
son SHA-256 est renvoyé par `/v1/model`.

## Routes

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/v1/analyses` (champ `fichier`, facultatifs `chambre` et `titre`, 80 caractères au plus) | Vidéo (`.mp4 .avi .mov .mkv`) ou squelette `.npz` (`sk`, `fps`, `size`) -> `analysis_id` ; 300 Mo au plus |
| GET | `/v1/analyses`, `/v1/analyses/{id}` | Liste ; état (`en_cours`, `termine`, `erreur`) et verdict (`chute`, `pas_de_chute`, ou `analyse_impossible` si rien n'a pu être mesuré) ; `complete_s` = secondes ajoutées au début d'un clip de moins de 3 s ; `n_personnes` suivies (vidéos seulement). La courbe et le squelette sont ceux de la personne de l'alerte |
| GET | `/v1/analyses/{id}/timeline` | Probabilités des 6 classes par fenêtre (`t` = centre, `t_dispo`), événements ; `seuil` = réglage actuel, `seuil_analyse` = celui qui a servi (nul si analyse ancienne) |
| GET | `/v1/analyses/{id}/squelette` | `{fps, size, points, video, mesures}` : points `(N, 17, 3)`, `null` si absent ; `video` = enregistrement du projet reconnu (`/v1/videos/{video}`) ou `null` ; `mesures` = angle du tronc, descente, immobilité par image ; 409 si l'analyse n'est pas terminée |
| GET | `/v1/events?verdict=&statut=&alerte=` | Événements ; `verdict=fausse_alarme` = atlas des erreurs |
| POST | `/v1/events/{id}/ack` `{"par": "..."}` | « J'y vais » ; seul le premier accusé compte |
| POST | `/v1/events/{id}/feedback` `{"verdict": "vraie_chute"\|"fausse_alarme"\|"autre", "commentaire": "..."}` | Qualification ; `commentaire` facultatif (500 caractères au plus) : absent, le précédent est gardé |
| GET, PUT | `/v1/settings`, `/v1/settings/alarm-budget` `{"fausses_alarmes_par_jour": 1}` | Budget -> seuil |
| GET, PUT | `/v1/zones?chambre=` `{"w": 320, "h": 240, "surfaces": [{"classe": "lit", "polygone": [[x, y], ...]}], "analyse_id": "..."}` | Lit, canapé, chaise, fauteuil roulant, sol, dessinés pour une chambre (12 zones, 3 à 20 points, dans l'image). `analyse_id` facultatif : recalcule la description de cette analyse |
| POST | `/v1/surveillance` `{"videos": [...]}` | Une chambre par vidéo (12 au plus, vide = choix par défaut), rejouées en même temps ; 503 si une vidéo est inconnue |
| GET | `/v1/surveillance` | `active`, `chambres` : `chambre`, `analysis_id`, `video`, `image`, `test`, `mouvement`, `alerte`, `t`, `personnes`, `fini` |
| GET | `/v1/videos`, `/v1/videos/{id}` | Vidéos que l'on peut choisir ; fichier MP4 d'une vidéo présente sur le poste |
| POST | `/v1/surveillance/fin` | Arrête ; chaque chambre est enregistrée comme une analyse |
| POST | `/v1/direct` `{"chambre": "...", "titre": "..."}` | Ouvre une séance en direct -> `analysis_id` ; 409 si une autre est ouverte |
| POST | `/v1/direct/{id}/image?t=` (corps : une image JPEG, 2 Mo au plus) | `personnes` (17 points, `etat`, `raison`, `scores` des 6 classes, `surface`), `evenements` nouveaux, `ms`, `fini` après 10 minutes |
| POST | `/v1/direct/{id}/fin` | Enregistre la séance comme une analyse |
| POST | `/v1/apercu` (champ `fichier`) | Vidéo que le navigateur ne lit pas (AVI) -> MP4 ; les deux fichiers sont effacés |
| WS | `/v1/ws/alerts` | `bonjour` (alertes ouvertes), puis `alerte`, `escalade`, `accuse` |
| GET | `/health`, `/v1/model` | Santé ; version et empreinte du modèle |

## Choix

- **Une alerte = un événement confirmé par le second regard (B2)**. Les annulés restent visibles (atlas), sans alerte.
- **Escalade (EF4)** : sans accusé en 60 s, l'alerte passe `escaladee`, une seule fois. Une boucle la vérifie chaque seconde.
- **Vie privée (EF5)** : la vidéo est effacée dès l'extraction du squelette, même en cas d'erreur ; seul le `.npz` est gardé.
- **Budget -> seuil** : lu dans `models/budget_seuils.json` (`[{seuil, fa_par_heure, rappel}]`), à produire avec B1
  sur les prédictions hors-pli. Choisit le meilleur rappel qui tient le budget. Sans ce fichier, le seuil reste 0,5 et
  `/v1/settings` le dit.
- **Zones d'une chambre** : chaque événement reçoit `surface` (`avant`, `apres`, `posture_apres`, `trajet`, `lisible`), ou
  `null` si rien n'est dessiné ou si la vidéo n'a pas les mêmes proportions que le dessin. C'est une **description** : elle ne
  change ni verdict, ni alerte, ni escalade. Un nouveau dessin vaut pour les prochaines analyses ; les anciennes gardent leur
  description, car le lit a pu être déplacé. `timeline` renvoie `zones`, celles qui ont servi.
- **Plusieurs personnes** : chacune est décrite avec son propre squelette. Seul le squelette montré est gardé, donc un dessin
  fait après coup ne recalcule que les événements de cette personne.
- **Surveillance (`src/surveillance.py`)** : une caméra simulée par chambre, vraie personne filmée (Le2i, UR Fall) rejouée à vitesse réelle, pose déjà
  extraite. Le serveur détecte et alerte même si aucune page n'est ouverte. Toutes les images sont lues dans l'ordre, même si le poste
  est chargé. **Vrai test** : avec `models/modeles_test.json`, chaque vidéo est jugée par un modèle entraîné sans sa scène (`test` vaut vrai ; dans Le2i, deux scènes partagent la même pièce : la vidéo est inconnue du modèle, pas toujours la pièce) ;
  si le modèle en service change, ces modèles de test ne sont plus utilisés tant que les nouveaux ne sont pas fournis.
- **Direct (`src/direct.py`)** : même modèle, mêmes fenêtres et même second regard que pour un fichier ; un test vérifie que les deux
  donnent le même verdict. `etat` : `calme`, `descente` (signe géométrique immédiat, jamais une alerte), `verification`,
  `alerte`, `annule`. L'image suivante part après la réponse : aucun retard ne s'accumule. HTTP plutôt que WebSocket : la clé
  d'accès passe dans l'en-tête et le relais nginx suffit. Séance muette 10 s (onglet fermé) : enregistrée et fermée.
- **Retard de l'alerte** : le modèle juge 3 s de mouvement, puis le second regard observe 1,5 s. Rien n'est annoncé avant la chute.
- **Modèle remplacé à chaud (`src/model/vivant.py`)** : `models/model.onnx` est relu quand il change. Un fichier illisible ou d'une
  autre forme est refusé, l'ancien reste, et `/health` donne `modele_erreur`. `models/model.json`, facultatif, porte `nom` et
  `seuil` ; un budget de fausses alarmes déjà choisi passe avant ce seuil.
- **Identifiants recollés (`src/suivi.py`)** : une personne perdue pendant sa chute puis retrouvée tout près garde son identifiant.
  Pour les vidéos et le direct. Effet mesuré sur 14 vidéos seulement (9 chutes difficiles, 5 sans chute), mesure de Mohamed du 21/12/2026 :
  aucune alerte gagnée ni perdue, deux instants décalés de 0,2 et 0,3 s ; bassin vu sur bien plus d'images (Coffee_room_01,
  vidéos 30 et 33 : de 0,63 et 0,45 à 0,99) ; moins de personnes comptées en trop sur 5 vidéos.
- **Limite du direct** : les images sont replacées sur une grille de 15 images/s, avec interpolation. Le2i est à 12,5 images/s, et
  l'entraînement ne fait pas cette interpolation. Un test compare le direct et l'envoi d'un fichier.
- **Analyse en tâche de fond** : l'envoi répond tout de suite (202) ; l'interface interroge l'état.
- **Non fait ici** : comptes et rôles, plusieurs caméras à la fois, caméra réseau (RTSP).

## Accès (B8)

- **Avec `AYN2_CLE`** (16 caractères au moins) : toutes les routes exigent l'en-tête `X-Cle-API`, sauf `/health` et la
  documentation. Le WebSocket aussi (refus : code 1008) ; un navigateur ne peut pas ajouter d'en-tête à un WebSocket,
  l'interface n'en utilise pas. L'interface demande la clé et la garde pour l'onglet.
- **Sans `AYN2_CLE`** : seule la machine locale est acceptée, et une demande envoyée par une page d'un autre site
  (en-tête `Origin` non local) est refusée, WebSocket compris. Derrière un relais installé sur la même machine, toutes
  les demandes paraissent locales : définir la clé dès que l'interface est accessible à d'autres.
- **Docker** : le relais nginx n'est pas « local » pour l'API, `AYN2_CLE` y est donc obligatoire.
- **Limites** : une seule clé partagée (on ne sait pas qui agit), pas de limite de tentatives, pas de chiffrement :
  hors de la machine locale, ajouter HTTPS devant le relais.

Générer une clé :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
