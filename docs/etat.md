# État du projet

Document de passation, à lire en début de session pour reprendre le travail. À tenir à jour à la fin de chaque étape importante.

Dernière mise à jour : décembre 2026, fin du prototype 1.

## Où en est-on

- **Phase 0 (fondations) : terminée.**
- **Phase 1 (prototype 1) : implémentée et testée.** Le détail est dans [`prototype-1.md`](prototype-1.md) (comment lancer, ce que valident les tests, mesures, limites connues).
- **Porte de la phase 1 → 2** (« aller-retour A → B → A sans rupture, rejeu déterministe ») :
  - aller-retour sans rupture et rejeu déterministe : **validés** par l'e2e ;
  - critère de fluidité (60 i/s, aucune image > 50 ms) : **pas encore mesuré sur la machine de référence** (Mac M1 Max). Le conteneur cloud où le prototype a été développé n'a qu'un rendu logiciel (SwiftShader, ~2 i/s). Il faut lancer `npm run banc` sur le M1 Max et consigner les résultats ici.
- **Phase 2 : pas commencée.** Voir « Suite du plan » plus bas.

## Organisation du dépôt

| Dossier | Contenu |
| --- | --- |
| `protocole/` | Protocole 0.1 : `SPEC.md`, schémas JSON (manifeste, seuil, atlas), schéma USD des seuils (`usd/`), messages host ↔ région, exécuteur de rejeu et empreinte d'état (TS) |
| `moteur/src/` | Moteur côté comportement (TS) : API importée par `comportement.ts` sous le nom `@mosaique/moteur` |
| `moteur/py/mosaique_moteur/` | Moteur côté build (Python) : terrain, bruit, formes, végétation, écriture USD, taxonomie, hasard seedé |
| `regions/foret`, `regions/canyon` | Les deux régions : `manifeste.json`, `scene.usda` (couche de l'auteur), `generateur.py` (géométrie au build), `comportement.ts` (Worker) |
| `atlas/proto.json` | L'atlas : régions, liaisons entre seuils, point de départ |
| `build/mosaique_build/` | Chaîne de build : région (générateur en sous-processus, contrats, esbuild du comportement), marche générée (`marche.py`), export glb tuilé (`export.py`, `glb.py`), monde (`monde.py`), CLI |
| `sur-moteur/src/` | Client navigateur (three.js) : `hote/Hote.ts` (boucle, streaming, passation, Workers), `monde/` (graphe, sol, décodeur glb en Worker, fabrique d'objets, détail tuilé), `regions/` (sandbox Worker), `lumiere/`, `rendu/`, `visiteur/` (visiteur, entrées, pilote scripté), `mesures/`, `ui/` |
| `tests/build/` | pytest : schémas, reproductibilité, build incrémental, contrats, écart |
| `tests/e2e/` | vitest + Playwright : traversée scriptée A → B → A, charge, mémoire, rejeu |
| `outils/` | `banc.mjs` (banc de fluidité), `capturer-video.mjs`, `verifier-python.mjs` |
| `dist/monde/` | Monde construit (non versionné) : `monde.json` + `noeuds/<id>/{sol.json, lointain.glb, detail.glb, comportement.js, noeud.json}` |

## Commandes

Installation, une fois : Node 22 et Python 3.9 à 3.14.

```bash
npm install && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

| Commande | Effet |
| --- | --- |
| `npm run dev` | Construit le monde (environ 9 s depuis le cache), puis lance Vite sur <http://localhost:5173> |
| `npm run monde` | Build du monde seul (environ 25 s à froid, incrémental ensuite) |
| `npm run demo` | Build de production servi sur <http://localhost:4173> |
| `npm test` | Tests unitaires TS (17) |
| `npm run typecheck` | `tsc` strict |
| `npm run test:build` | pytest (32 tests, environ 3 min 30) |
| `npm run test:e2e` | Traversée de bout en bout dans Chromium (11 tests, environ 5 min ; demande `npm run monde` avant) |
| `npm run banc` | Banc de fluidité dans un vrai navigateur avec GPU ; écrit `tests/resultats/banc.json` |
| `npm run video` | Capture vidéo image par image vers `docs/media/traversee.mp4` |

Paramètres d'URL utiles : `?pilote=traversee`, `&bench`, `&vitesse=2`, `&ombre=1024`, `&dpr=1`, `&portee=0.7`, `&televersement=2`, `&ombres=0`. La touche <kbd>F3</kbd> affiche le HUD de debug (graphe, Workers, chargements, mémoire GPU) ; <kbd>T</kbd> téléporte quand le HUD est ouvert.

## Architecture en bref

- **Build** : chaque région est construite indépendamment. Le générateur tourne dans un sous-processus limité dans le temps. On compose ensuite la couche de l'auteur et la couche générée en USD, on vérifie les contrats, puis on exporte. La marche entre deux seuils est générée au build selon l'écart entre leurs descripteurs ; seul l'archétype « élément naturel » (le col) existe aujourd'hui. Un seuil libre reçoit une terra incognita. Le cache est indexé par le contenu.
- **Contrats vérifiés au build** :
  - seuils sur le bord ;
  - terrain égal au profil déclaré du seuil à 1 cm près ;
  - seuil accessible ;
  - budgets de triangles et de mémoire GPU ;
  - code de comportement sans réseau, sans horloge, sans `eval`, et sans autre import que `@mosaique/moteur`.
- **Export** :
  - le détail est découpé en tuiles de 32 m ;
  - chaque instancier porte `mosaique:portee` (distance d'affichage) et `mosaique:ombre` ;
  - les instances utilisent EXT_mesh_gpu_instancing ;
  - les extras glTF portent `mosaique.tuile {cle, centre, rayon}`.
- **Client** :
  - **Streaming** : il suit le graphe. Le sol et le lointain sont chargés jusqu'à distance 2. Le détail est chargé pour le nœud courant et ses voisins, et préchargé à 70 m d'un port.
  - **Décodage** : chaque glb est décodé dans un Worker (`decodeur.worker.ts`, décodeur propre à Mosaïque, sans GLTFLoader).
  - **Ajout du détail** : il entre tuile par tuile, sous un budget de 4 Mo et 4 ms par image. Chaque tuile est téléversée sans être dessinée (`drawRange` 0,0, voir `Rendu.televerser`).
  - **Libération** : un détail qui n'est plus voulu est libéré après 6 s.
- **Régions** : leur code tourne dans un Worker sandboxé (option B) qui n'émet que des commandes déclaratives. La passation se fait par `sortie` / `entree`. Les messages sont journalisés pour le rejeu ; le Worker est suspendu 4 s après qu'on l'a quitté, et son état est sauvegardé.
- **Lumière** : un champ spatial et une heure qui glisse le long de la marche. Bus d'événements inter-régions : la cloche de la forêt (`cloche.sonnee`) allume les balises du canyon.

## Charge actuelle (référence pour les mesures)

| Nœud | Triangles | Uniques | Instances | Tuiles | GPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Forêt | 5,80 M | 418 k | 49 938 | 36 | 10,3 Mo |
| Canyon | 3,13 M | 597 k | 30 411 | 48 | 11,5 Mo |
| Marche (col) | 963 k | 288 k | 9 409 | 24 | 5,2 Mo |
| Terra incognita | 18 k | 5,5 k | 49 | 4 | 0,1 Mo |

Dernier e2e (SwiftShader) :

| Mesure | Valeur |
| --- | --- |
| Pic de charge | 4,7 M triangles, 934 appels, 27,2 Mo GPU |
| Décodage d'un glb | ≤ 13 ms (dans le Worker) |
| Ajout du canyon | 13 images, ≤ 4,5 ms par image |
| Rechargement de la forêt | 15 images, ≤ 6,5 ms par image |
| Mémoire avant B → pic → fin | 227 géométries / 15,7 Mo → 347 → 227 / 15,7 Mo (pas de fuite) |

## Pièges connus

- **Reproductibilité du build** : il est vérifié octet pour octet, et identique entre Python 3.9 / usd-core 26.8 / numpy 2.0 et Python 3.13 / usd-core 26.11. Pour la préserver :
  - hacher les chemins en relatif et en `as_posix` ;
  - garder des ordres de parcours stables ;
  - esbuild reçoit `cwd` = dossier de la région et un alias pour `@mosaique/moteur`, et on retire les commentaires de chemin `// x.ts` qu'il insère.
- **`dist/` n'est pas versionné.** Sans monde construit, Vite renvoie `index.html` à la place de `monde.json`. Le client affiche alors « monde introuvable ».
- **Téléversement GPU sans coût visible** : three téléverse les attributs dans `objects.update` et les indices dans `bindingStates.setup`. Un rendu avec `drawRange` (0,0) suffit donc à tout téléverser sans dessiner.
- **Le test de raccord rompu** (`test_contrats`) altère le générateur avec `(lambda *a, **k: None)(` : le générateur se recale sinon tout seul sur le profil du seuil.
- **Les mesures de fluidité dans le conteneur cloud ne veulent rien dire** (rendu logiciel). Seul le banc sur une vraie machine compte.
- **Budgets des manifestes** : 9 000 000 triangles et 96 Mo GPU par région.

## Suite du plan

1. **Fermer la porte de la phase 1** : lancer `npm run banc` (et `-- --tours 3`) sur le M1 Max et noter les résultats ici. Si le critère n'est pas atteint, essayer d'abord, avec `npm run banc -- --url '...'` : `&ombre=1024`, `&dpr=1`, `&portee=0.7`, `&televersement=2`. Ensuite seulement toucher au contenu ou au moteur de rendu.
2. **Décisions à prendre avant la phase 2** (questions ouvertes de la roadmap) :
   - direction artistique : un style imposé, une famille de styles, ou un style libre par région ;
   - langage des comportements : JavaScript (actuel) ou Luau.
3. **Phase 2, « Un monde de régions »** (porte : des régions de plusieurs auteurs parcourues d'un seul tenant). Ordre proposé :
   1. Atlas en graphe plus grand (4 à 6 régions, embranchements, boucles) : streaming sur un graphe non linéaire.
   2. Les quatre archétypes de marches. Interpolation (faible écart) et transition architecturale (fort écart) manquent ; l'élément naturel existe.
   3. Changement d'échelle : la marche fait varier la taille du visiteur (vitesse, caméra, physique) ; archétype zoom.
   4. Ambiance injectée (heure, saison, météo), avec exception déclarée par la région ; elle part du champ de lumière actuel.
   5. Lointains à grande distance : vue depuis un sommet, voisins de voisins stylisés.
   6. Skill « créer une région » v1, avec ses contrôles automatiques : schéma, budgets, rejeu, seuils atteignables, sortie possible, bot aléatoire sans blocage, captures pour se relire.

## Conventions

- Tout est en français : code (identifiants), commentaires, documentation, messages de commit.
- Commits réguliers et petits, avec un message qui explique le pourquoi. Pas d'identifiant de modèle dans les commits.
- Ajouter ou mettre à jour un test avec chaque fonctionnalité. Lancer `npm run typecheck` et `npm test` avant de committer ; `npm run test:build` si le build change ; `npm run test:e2e` si le client ou le streaming change.
- Tenir ce document à jour.
