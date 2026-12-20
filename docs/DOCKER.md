# B9 : lancer AYN² Care avec Docker

Deux conteneurs : `api` (FastAPI, modèle ONNX, lecture des vidéos) et `ui` (interface servie par nginx, qui relaie
`/api` vers l'API). Seule l'interface est ouverte, et seulement sur cette machine : http://localhost:8080.

## Premier lancement

1. Démarrer Docker Desktop.
2. Créer le fichier `.env` (jamais commité) à partir de `.env.example`, avec une clé tirée au hasard :
   ```powershell
   python -c "import secrets; print('AYN2_CLE=' + secrets.token_urlsafe(32))" | Out-File -Encoding ascii .env
   ```
3. Copier `model.onnx` dans `models/` (sans lui : moteur de démonstration, signalé par l'interface).
4. Générer les scénarios de démonstration : `python ui/demo/scenarios.py`.
5. Construire et lancer :
   ```powershell
   docker compose up -d --build
   ```
6. Ouvrir http://localhost:8080 et saisir la clé du fichier `.env`.

Arrêter : `docker compose down`. Les analyses restent dans le volume `donnees` ; `docker compose down -v` les efface.

## Pannes prévues

| Panne | Comportement |
|---|---|
| L'API plante ou Docker redémarre | Conteneurs relancés automatiquement (`restart: unless-stopped`) |
| L'API ne répond plus | Contrôle de santé toutes les 10 s ; l'interface affiche « L'API ne répond pas » et réessaie toutes les 2 s |
| Démarrage | L'interface attend que l'API réponde avant de démarrer |
| Arrêt pendant une analyse | Au redémarrage, l'analyse passe en erreur (« renvoyer le fichier ») et la vidéo restée sur le disque est effacée |
| `model.onnx` absent | Moteur de démonstration ; bandeau dans l'interface, `"demo": true` dans `/health` |
| Clé absente dans `.env` | `docker compose` refuse de démarrer et dit quoi faire |
| Pas d'Internet | Rien ne change : les poids de la pose sont dans l'image |

Non prévu : le contrôle de santé ne relance pas une API bloquée mais vivante (Docker le signale seulement
`unhealthy`) ; pas de sauvegarde automatique du volume `donnees`.

## Choix

- **torch pour processeur seul** : pas de carte graphique sur un poste de soins ; l'image est bien plus légère.
- **Modèle monté, pas copié** : `model.onnx` n'est pas dans le dépôt ; le remplacer ne demande pas de reconstruire.
- **Utilisateur non administrateur** dans le conteneur de l'API.
- **Clé obligatoire** : vues de l'API, les demandes relayées par nginx ne viennent pas de la machine locale (voir B8).
