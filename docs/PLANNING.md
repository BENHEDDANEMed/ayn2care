# Planning (proposition)

> Document de départ, gardé comme trace. Depuis : B4, B8 et B9 ont été faits par Mohamed ([B8](B8_securite.md), [DOCKER.md](DOCKER.md)).
> Les notifications Telegram / email, la caméra en direct et les rôles n'ont pas été faits.

Durées à valider ensemble, en jours de travail. J1 = premier jour où B a reçu les fichiers du §9 de
[CONTRAT.md](CONTRAT.md). La date de rendu n'est pas encore notée ici : **à compléter**, puis compter à rebours.

| Jour | Zineb (B) | Mohamed (A) | Terminé quand |
|---|---|---|---|
| J0 | Relire le contrat | Livrer les fichiers du §9, fusionner sa branche | Les 4 tests passent chez les deux |
| J1 | B1 : métriques | Confirmer le rappel (110 ou 118 chutes) | Un seul script redonne les chiffres du rapport |
| J2-J3 | B2 : second regard, `decider` | Relire B2, dépendances, notebooks avec sorties | Fausses alarmes et rappel comparés avant / après |
| J4 | B3 : analyse des FP / FN | B4 : tableau par scène, aide sur B3 | Chaque erreur a une cause |
| J5 | B5 : API | B9 : Docker | Une vidéo envoyée renvoie ses événements |
| J6-J7 | B6, B7 : interface | B8 : sécurité | Parcours complet : vidéo, courbe, alerte, accusé |
| J8 | C3 : rapport et démo | C3 : rapport et démo | Démo rejouée deux fois sans erreur |
| J9 | Marge, répétition orale | Marge, répétition orale | Chacun explique la partie de l'autre |

B4, B8 et B9 sont proposés à Mohamed parce que la partie A est presque terminée. À valider ensemble.

## Rester dans les temps
- **Chemin critique** : fichiers de A -> B1 -> B2 -> B3 -> rapport. Un retard ici décale tout.
- **Ne pas attendre** : l'interface peut démarrer dès J1 sur une réponse d'API fictive.
- **Point de 10 minutes chaque soir** : fait, bloqué, suite.
- **Blocage de plus d'une demi-journée** : on le dit tout de suite et on simplifie.

## Si le temps manque, couper dans cet ordre
1. Notifications Telegram / email
2. WebSocket (l'interface interroge l'API toutes les 2 s)
3. Flux caméra en direct (garder l'import de vidéo)
4. Rôles multiples (garder une connexion simple)

À ne jamais couper : B1, B2, B3 et le rapport. C'est le cœur du sujet 16.
