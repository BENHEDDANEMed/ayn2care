# B8 : sécurité et protection des données

Périmètre : un prototype universitaire, lancé sur un poste local, testé avec des bases publiques. **Il n'est pas prêt
pour une installation réelle** auprès de résidents.

## 1. Données conservées par le prototype

| Donnée | Conservée ? | Où |
|---|---|---|
| Vidéo envoyée | Non : effacée après l'extraction du squelette, même en cas d'erreur | `data/api/tmp` pendant le traitement |
| Squelette (17 points par image) | Oui, sans limite de durée | `data/api/squelettes` |
| Alertes, chambre, titre, commentaire, nom du soignant | Oui, sans limite de durée | base SQLite `data/api/ayn2care.db` |
| Clé d'accès | Non écrite par l'API ; gardée par le navigateur le temps de l'onglet | variable `AYN2_CLE` |

Aucune image n'est gardée, ni hors événement ni pendant un événement. Deux restes possibles dans `data/api/tmp` : une
vidéo si le serveur est tué pendant le traitement, et un fichier `.npz` refusé. Ils ne sont pas nettoyés au redémarrage.

Un squelette ne montre ni visage ni décor, mais reste une donnée personnelle : associé à une chambre et à une heure,
il permet d'identifier la personne, et une chute renseigne sur sa santé.

## 2. Mesures en place

| Risque | Mesure |
|---|---|
| Accès non autorisé à l'API ou au flux d'alertes | Clé d'accès (`AYN2_CLE`) ; sans clé, machine locale seulement |
| Divulgation de la vidéo | Vidéo effacée ; l'interface dessine le squelette |
| Fichier piégé | Extension contrôlée (le contenu n'est pas inspecté), 300 Mo au plus, `.npz` lu avec `allow_pickle=False` |
| Envoi des données à un service extérieur | Traitement et stockage locaux |
| Secrets ou données dans le dépôt | `data/`, `models/`, `.env` et les vidéos sont ignorés par Git |

Détail de la clé d'accès et commande pour la générer : [API.md](API.md).

## 3. Écarts avec la conception

| Prévu | Fait | Raison et conséquence |
|---|---|---|
| JWT, comptes, quatre rôles, mots de passe hachés | Une clé partagée | Temps limité (le planning permet de simplifier les rôles). On ne sait pas qui agit : le nom du soignant est déclaratif, et toute personne ayant la clé peut changer le seuil. |
| HTTPS | Non | Sur la machine locale seulement. Sur un réseau, la clé et les données circuleraient en clair. |
| Clips chiffrés de 10 s par alerte, supprimés après 30 jours | Aucun clip | Moins de données, mais le soignant ne peut pas revoir la scène. |
| Nombre de requêtes limité | Non | Une clé peut être essayée sans limite : d'où 16 caractères au moins, à tirer au hasard. |

Non prévu non plus : chiffrement du disque et de la base, journal des consultations, durée de conservation.

## 4. Cadre légal marocain : loi 09-08 et CNDP

| Article | Contenu | Conséquence pour AYN²Care |
|---|---|---|
| 1 | L'image est une donnée personnelle ; la santé est une donnée sensible | Vidéo et alertes de chute sont concernées |
| 3 | Données non excessives, conservées pas plus que nécessaire | Squelette au lieu de vidéo ; **durée de conservation à fixer** |
| 4 | Consentement, sauf exceptions (dont l'intérêt vital d'une personne incapable de consentir) | Recueillir l'accord du résident ou de son représentant |
| 5, 7, 8, 9 | Information, accès, rectification, opposition | Affichage et procédure à prévoir ; rien dans le prototype |
| 12 et 21 | Données sensibles : autorisation préalable (par la loi, sinon par la CNDP) | **Autorisation avant toute installation réelle** |
| 23 | Mesures de sécurité adaptées au risque ; contrat avec tout sous-traitant | La section 3 liste ce qui manque |
| 43 et 44 | Transfert à l'étranger encadré | Garder l'hébergement au Maroc |

La CNDP a publié un modèle de demande pour la vidéosurveillance dans les **établissements de santé**
(délibération D-942-2025 du 28/11/2025) : caméras seulement là où une surveillance visuelle constante est nécessaire,
information des personnes avec la référence de l'autorisation, conservation de six mois au plus après la sortie du
patient, transfert à l'étranger soumis à autorisation. Il reste à vérifier auprès de la CNDP si une maison pour
personnes âgées entre dans ce champ, et comment une caméra en chambre y est traitée.

## 5. À faire avant une installation réelle

1. Autorisation de la CNDP, information et consentement des résidents.
2. HTTPS, comptes individuels avec rôles, journal des accès, limite des tentatives.
3. Durée de conservation et suppression automatique, chiffrement du disque.
4. Nettoyage de `data/api/tmp` au démarrage.

## Sources

- [Loi n° 09-08, texte publié par le ministère de la Justice](https://adala.justice.gov.ma/api/uploads/2024/04/30/Protection%20des%20personnes%20physiques-1714464099884.pdf)
- [CNDP, délibération D-942-2025](https://www.cndp.ma/wp-content/uploads/2025/12/Deliberation-n%c2%b0-D-942-2025-du-28112025-relative-au-modele-type-de-demande-dautorisation-de-mise-en-place-dun-systeme-de-videosurveillance-dans-les-etablissements-de-sante.pdf)
