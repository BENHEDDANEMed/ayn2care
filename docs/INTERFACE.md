# Interface AYN² Care (B6, B7)

React + Vite, mêmes outils et même organisation que l'interface du projet MLOps « prix des médicaments ».
Décision de Zineb (19/12/2026) : **pas de Streamlit**. Le style suit le modèle choisi (vert sapin, citron, lavande).

## Lancer

Double-clic sur `demarrer.cmd`. Ou, à la main, trois commandes, depuis la racine du dépôt (Node 22 et le `.venv` de l'API) :

```powershell
$env:AYN2_DATA = "data/api_demo"; .venv\Scripts\python -m uvicorn api.main:app --port 8000
```

```powershell
.venv\Scripts\python ui/demo/scenarios.py
```

```powershell
cd ui; npm ci; npm run dev
```

Puis ouvrir http://localhost:5173. Autre adresse d'API : variable `API_URL` avant `npm run dev`.
Tests : `npm test` dans `ui/`, et `.venv\Scripts\python tests\test_ui.py` à la racine.

## Comment c'est rangé (`ui/`)

| Fichier | Rôle |
|---|---|
| `src/api.js` | Seul fichier qui parle à l'API, par HTTP |
| `src/donnees.jsx` | Données communes, relues toutes les 2 s ; « J'y vais » ; nom du soignant |
| `src/textes.js` | Raisons techniques → phrases simples, nombres en français |
| `src/nuit.js` | Calculs d'affichage du Poste de nuit (fonctions pures) |
| `src/lecture.js` | Calculs du lecteur (points visibles, étape connue à l'instant t) et vidéo gardée dans l'onglet |
| `src/analyse.js` | Calculs de la page d'analyse : repères de la frise, règles du second regard, étape en cours |
| `src/composants/` | `Cadre` (navigation, alertes), `CarteAlerte`, `Lecteur` (vidéo, squelette, commandes), `Frise` (score et moments clés), `Verdict` (colonne de droite), `Onglets` et `Etapes` (explications), `Urgence` (panneau, barre fine, pastille), `Plan` (zones dessinées), `Scene` (squelette et cadre sur l'image), `Soignant`, `ui` (cartes, pastilles) |
| `src/pages/` | `Poste` (accueil), `Direct` (toutes les chambres), `Analyser`, `Resultat`, `Zones` (dessiner le lit et le sol), `Alertes` |
| `demo/scenarios.py` | Cinq cas réels (Le2i, UR Fall) si `data/processed/` est là, sinon cinq squelettes synthétiques ; écrits dans `public/demo/` (non versionné) |
| `Dockerfile`, `nginx/` | Image de production : fichiers statiques et relais `/api` (voir [DOCKER.md](DOCKER.md)) |

## Pourquoi ces choix

- **Tout en une vue** : dès 1024 × 600, la page remplit la fenêtre sans défiler (variante `vue:` de `styles.css`), avec le cadre de l'interface MLOps. Les tailles suivent la fenêtre, et chaque carte mesure sa place (`useHauteur`) pour choisir son nombre de lignes. Les listes longues défilent dans leur carte. Plus petit, ou avec un fort zoom : les cartes s'empilent et la page défile.
- **Relais `/api`** : le navigateur ne voit qu'une adresse, donc pas de problème CORS, et l'adresse de l'API change sans toucher au code.
- **Relecture toutes les 2 s** plutôt que WebSocket : plus simple, et une alerte reste visible en moins de 3 s. Le WebSocket existe dans l'API si besoin.
- **L'interface ne décide rien** : verdict, seuil et escalade viennent de l'API. Elle traduit et met en forme.
- **Pas de faux chiffre** : donnée absente = « pas encore disponible » ; une mini-courbe n'apparaît qu'à partir de deux valeurs réelles.
- **Courbe du score en traits droits** : un lissage inventerait des valeurs entre deux fenêtres.
- **Lecteur : on ne montre que ce que le système savait** : une fenêtre centrée sur 4 s n'est connue qu'à 5,5 s (`t_dispo`), son point apparaît donc à 5,5 s. On voit ainsi pourquoi l'alerte arrive après la chute. Au repos, le lecteur est placé à l'instant de la décision, ou à la fin s'il n'y en a pas.
- **Lecteur : la vidéo donne l'heure** quand elle est là, le squelette, la frise et les onglets la suivent. Elle est relue depuis le disque de l'utilisateur et perdue au rechargement ; le serveur l'a déjà effacée. Les navigateurs ne lisent pas tous les `.avi` : squelette seul, avec un message. Clavier : espace pour lire, flèches pour ± 0,5 s.
- **Blocs réunis dans la frise** : si deux analyses d'une chambre se touchent, on garde l'état le plus urgent et on écrit le nombre. L'heure n'est jamais décalée.
- **« Résultat à vérifier » sous 60 % d'images avec une personne visible** : choix d'affichage (`COUVERTURE_FAIBLE`), pas une mesure.
- **Couleur toujours doublée d'un mot**, police embarquée (Plus Jakarta Sans, licence OFL) : l'interface marche sans Internet.
- **Squelette dessiné sur la vraie vidéo.** Sur la page d'analyse, aucun cadre autour de la personne : l'action est écrite dans un coin. En direct, un cadre entoure encore les points visibles (ce n'est pas la boîte du détecteur). Sans vidéo (page rechargée), fond bleu nuit et bouton « Rouvrir la vidéo ».
- **Revoir la scène** : si le squelette vient d'un enregistrement du projet (`data/videos`), sa vraie vidéo est montrée dessous. Une vidéo envoyée reste effacée.
- **Page d'analyse** : à gauche la vidéo et sa frise, à droite le verdict (5 secondes pour un soignant) puis cinq onglets (2 minutes pour comprendre la décision), le tout en une vue, sans défiler. Fenêtre basse ou très large : textes resserrés (variante `bas:`). Tout suit le même instant. Sur téléphone, les trois réponses passent avant la vidéo.
- **Frise** : « Chute » est à l'instant de la chute, « Descente suspecte » à l'instant où le modèle l'a su (`t_dispo`), donc après la chute.
- **Onglet Décision** : la règle qui a tranché est lue dans la `raison` de l'API, l'interface ne rejuge rien. Si les règles ont décidé seules, c'est écrit, sans score de 0.
- **Chambres en direct** : jusqu'à 12 caméras simulées, suivies en même temps par le serveur. Vraie vidéo si elle est sur le poste, sinon squelette sur fond bleu nuit. Filtres : toutes, en mouvement, chute possible. L'image est placée à l'instant analysé, donc le squelette tombe sur la personne.
- **Panneau urgent** (`Urgence.jsx`) : une nouvelle alerte s'affiche une fois en grand, avec son heure. On le ferme (croix, Échap) ou on le glisse sur le côté : il reste une pastille avec le nombre d'alertes, et l'escalade continue. Seul « J'y vais » prend l'alerte en charge. Le panneau revient pour une nouvelle alerte ou une escalade. Sur la page d'une analyse, c'est une barre fine en haut, pour les autres alertes seulement.
- **AVI** : si le navigateur ne lit pas la vidéo, le serveur en renvoie une copie MP4 et n'en garde rien.
- **Zones dessinées à la main, une fois par chambre** : la caméra est fixe, un modèle de plus n'est donc pas nécessaire. On ajoute une forme, puis on tire ses quatre coins (souris, doigt ou flèches du clavier). La photo de la chambre reste dans le navigateur.
- **La position précise l'alerte, elle ne l'annule jamais** : « allongée sur le lit » aide à trier, mais une chute du lit ou sur le lit reste une chute. L'effet sur les fausses alarmes n'est pas mesuré : il faudra dessiner les zones des vraies vidéos.

## Reste à faire

Atlas des erreurs, Réglages, page « Comprendre le projet ». La clé d'accès (B8) est en place ; les comptes individuels ne sont pas faits.
