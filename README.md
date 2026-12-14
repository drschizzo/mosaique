# Mosaïque

Une OASIS ouverte : des mondes hétérogènes, créés par n'importe qui avec une skill et un moteur générique, assemblés automatiquement en un seul univers où l'on passe d'un monde à l'autre en marchant.

- Code libre, contenu sous licences Creative Commons, bibliothèques fédérées : personne ne possède le monde.
- Le sur-moteur possède le rendu, le visiteur et les frontières ; chaque monde tourne dans une sandbox et lui parle par un protocole étroit.
- USD pour décrire et composer, glTF pour livrer au navigateur.

## Documentation

- [Prototype 1](docs/prototype-1.md) : lancer la démo, les tests et le banc de fluidité ; état des critères.
- [Protocole 0.1](protocole/SPEC.md) : contrat entre le sur-moteur et une région.
- [Roadmap de référence](docs/roadmap.md) : vision, décisions actées, architecture, contrat d'un monde, frontières, formats, sécurité, skills, ouverture, phases et cadre du prototype 1.

## État

Phase 1 : le [prototype 1](docs/prototype-1.md) est implémenté. Une forêt et un canyon, écrits séparément, sont reliés par un col généré au build. On les traverse à pied, aller et retour, sans écran de chargement. Sonner la cloche de la forêt allume les balises du canyon. Le build est reproductible et incrémental, et le rejeu est déterministe ; tout cela est couvert par des tests. Seul le critère de fluidité (60 i/s, aucune image > 50 ms) reste à valider sur la machine de référence (Mac M1 Max), avec `npm run banc`.

```bash
npm install && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
npm run demo
```

Puis ouvrir http://localhost:4173.

| Dossier | Rôle |
| --- | --- |
| `protocole/` | Spécification 0.1, schémas JSON et USD, exécuteur de référence (déterminisme, empreintes) |
| `moteur/` | Moteur générique : API des comportements (TS) et bibliothèque de génération (Python) |
| `build/` | Construction d'un monde : régions, contrats, marches, terra incognita, export glTF |
| `regions/foret`, `regions/canyon` | Les deux régions, chacune dans son dossier |
| `atlas/proto.json` | L'atlas : régions, liaisons, départ, heure du monde |
| `sur-moteur/` | Le client navigateur : seul à dessiner |
| `tests/`, `outils/` | Tests de build et de bout en bout, banc de fluidité, capture vidéo |
