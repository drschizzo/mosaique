# Mosaïque

Monde 3D composé de régions écrites séparément, reliées par des marches générées au build.

- **Commencer par lire [`docs/etat.md`](docs/etat.md)** : état du projet, organisation du dépôt, commandes, pièges connus, suite du plan. Le mettre à jour à la fin de chaque étape importante.
- Vision et plan d'ensemble : [`docs/roadmap.md`](docs/roadmap.md). Prototype 1 en détail : [`docs/prototype-1.md`](docs/prototype-1.md). Protocole : [`protocole/SPEC.md`](protocole/SPEC.md).
- Tout est en français (code, commentaires, docs, commits).
- Machine de référence : Mac M1 Max.
- Avant de committer : `npm run typecheck && npm test` ; `npm run test:build` si le build Python change ; `npm run test:e2e` si le client change.
