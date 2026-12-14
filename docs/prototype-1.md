# Prototype 1 : deux régions et une marche

État du [prototype 1 de la roadmap](roadmap.md#prototype-1--deux-régions-et-une-marche) : ce qui est fait, comment le lancer, comment le mesurer, et ce qui reste à valider.

![Traversée forêt → col → canyon](media/traversee.jpg)

Vidéo de la traversée A → B → A : [`media/traversee.mp4`](media/traversee.mp4). Elle a été capturée image par image, à pas fixe, avec `npm run video` ; la vitesse de marche est doublée.

## Lancer

Prérequis : Node 22, Python 3.11 ou plus récent.

```bash
npm install
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
npm run demo
```

`npm run demo` construit le monde (`dist/monde`), puis le client de production, et le sert sur <http://localhost:4173>. Pendant le développement, on utilise plutôt `npm run monde` puis `npm run dev`. Il faut relancer Vite après chaque build du monde.

Commandes : <kbd>W A S D</kbd> ou <kbd>Z Q S D</kbd> pour marcher, <kbd>Maj</kbd> pour courir, la souris pour regarder, <kbd>E</kbd> pour sonner la cloche et <kbd>F3</kbd> pour les détails (graphe, Workers, chargements, lumière). En mode détails, <kbd>T</kbd> téléporte d'une région à l'autre (outil de débogage du jalon 3).

Paramètres d'URL utiles :

| Paramètre | Effet |
| --- | --- |
| `?pilote=traversee` | Traversée scriptée A → cloche → B → balises → A, avec la vraie physique |
| `?pilote=terra` | Va jusqu'au seuil libre et entre dans la terra incognita |
| `&bench` | Affiche le bilan de fluidité à la fin de la traversée |
| `&vitesse=2` | Multiplie la vitesse du visiteur |
| `&dpr=1`, `&ombres=0`, `&ombre=1024` | Résolution de rendu, ombres, taille de la carte d'ombre |
| `&capture=30` | Le temps n'avance que par appels à `mosaique.image(1/30)` (capture vidéo) |
| `&debug` | Ouvre directement le panneau de détails |

## Ce qui est fait

| Livrable | Où |
| --- | --- |
| Monorepo | `protocole/`, `moteur/`, `sur-moteur/`, `build/`, `regions/foret/`, `regions/canyon/`, `atlas/proto.json` |
| Protocole 0.1, manifeste v0, seuil de bordure | [`protocole/SPEC.md`](../protocole/SPEC.md), `protocole/schemas/`, schémas USD codeless dans `protocole/usd/` |
| Région A : forêt tempérée, en plein jour | `regions/foret/` : sentier, ruisseau, cloche sur un portique (`cloche.sonnee`), seuil vers B et seuil libre |
| Région B : canyon au crépuscule | `regions/canyon/` : piste, huit balises qui s'allument en séquence à l'écoute de `cloche.sonnee`, heure imposée à 20 h 06 |
| Générateur de marche v0 et terra incognita | `build/mosaique_build/marche.py` : écart 0,78 entre les seuils, donc archétype « élément naturel » (col rocheux). Le seuil libre débouche sur une terra incognita brumeuse avec une invitation |
| Client sur-moteur | `sur-moteur/src/` : visiteur, streaming par le graphe, Workers sandboxés, passation `sortie` / `entree`, champ de lumière, bus d'événements |
| Tests automatiques | Voir plus bas |
| Démo et vidéo | `npm run demo`, `docs/media/traversee.mp4` |

### Fonctionnement en bref

- **Build** (`npm run monde`, environ 4 s à froid) : pour chaque région, le build exécute le générateur dans un sous-processus limité dans le temps. Il compose ensuite la couche de l'auteur et la couche générée en USD, vérifie les contrats (seuils sur le bord, terrain égal au profil déclaré à 1 cm près, seuil accessible, budget de triangles, code de comportement sans réseau, sans horloge, sans `eval` et sans import autre que `@mosaique/moteur`), puis exporte le détail, le lointain et la grille de sol. Pour chaque liaison, il calcule l'écart entre les deux seuils, choisit l'archétype, génère la marche dans son propre repère et vérifie les coutures. Chaque seuil libre reçoit une terra incognita. Le résultat est composé en un stage USD de contrôle (payloads), puis écrit dans `dist/monde/monde.json` et `dist/monde/noeuds/<id>/`. Le cache est indexé par le contenu : modifier B ne reconstruit que B.
- **Graphe localement euclidien** : il n'y a pas de coordonnées globales. Le nœud courant sert d'origine, et ses voisins sont placés en faisant coïncider leurs ports. À chaque passation, le monde est ré-enraciné. Le visiteur ne voit rien bouger.
- **Streaming** : le sol et le lointain sont chargés jusqu'à distance 2 dans le graphe. Le détail est chargé pour le nœud courant et les marches adjacentes. À 70 m du port d'une marche, le client précharge le détail de la région suivante et démarre son Worker. Dans le col, la bascule du lointain au détail se fait au point le plus encaissé, quand la vue est masquée. Un Worker qu'on quitte est suspendu après 4 s ; son état est sauvegardé et rendu à la reprise.
- **Exécution, option B** : le code d'une région tourne dans un Worker sans DOM ni réseau, avec des API neutralisées et un hasard seedé. Il n'envoie que des commandes déclaratives (`definir`, `animer`, `creer`, `supprimer`) que le sur-moteur interprète. Il ne touche jamais au rendu.
- **Lumière** : un champ spatial. L'heure du monde est 13 h 30 ; le canyon impose 20 h 06. Le long de la marche, l'heure, l'azimut du soleil et la brume sont interpolés selon l'abscisse.

## Tests

| Commande | Ce qu'elle vérifie |
| --- | --- |
| `npm test` | Unitaires (Vitest) : exécuteur du protocole et déterminisme, placement par ports, bus d'événements, continuité du champ de lumière (sur tout le cadran), sol et collisions |
| `npm run test:build` | Build (pytest) : schémas, build reproductible (deux builds à froid, dans deux dossiers différents, donnent des octets identiques), build incrémental (modifier l'intérieur du canyon ne reconstruit que le canyon, et les autres fichiers restent identiques), contrats (raccord rompu, comportement interdit, budget dépassé, seuil hors bord ou absent, genres incompatibles), écart et placement |
| `npm run test:e2e` | De bout en bout (Chromium, nécessite `npm run monde` au préalable) : traversée scriptée A → B → A, puis rejeu dans Node des sessions enregistrées de chaque région |
| `npm run typecheck` | TypeScript strict |

Le test de bout en bout vérifie les critères suivants :

- **Aller-retour sans téléportation** : la suite des passations est exactement `foret-canyon`, `canyon`, `foret-canyon`, `foret`.
- **Worker de B démarré avant son seuil** : il démarre alors que le visiteur est encore dans la forêt (vers 7,7 s de traversée en vitesse 2), et le détail de B est prêt (8,0 s) bien avant l'entrée dans B (25,1 s).
- **Pas de détail étranger visible** : à chaque image, le client vérifie que le détail d'aucune autre région n'est visible depuis l'intérieur d'une région. Le compteur doit rester à 0.
- **Couplage par événement seulement** : le bus contient uniquement `foret → cloche.sonnee`, le canyon ne reçoit que cet événement, et ses balises sont allumées dans l'état sauvegardé.
- **Rejeu déterministe** : les messages reçus par chaque Worker (`init`, `tick`, `entree`, `sortie`, `evenement`…) sont journalisés à travers les suspensions. Rejoués dans Node, ils redonnent l'empreinte d'état du navigateur, et la chaîne d'états sauvegardés est contrôlée à chaque reprise. Un test vérifie aussi qu'une entrée modifiée change l'empreinte.

## Fluidité et machine de référence

Critère : **60 images/s de moyenne et aucune image au-delà de 50 ms** pendant la traversée, sur la machine de référence : un **Mac M1 Max** (GPU 24 ou 32 cœurs, écran Retina). Pour le mesurer :

```bash
npm run banc
```

Le banc reconstruit le monde et le client de production, ouvre une fenêtre Chromium visible avec le vrai GPU, puis fait la traversée à vitesse de marche réelle. Il affiche ensuite le bilan et l'écrit dans `tests/resultats/banc.json`. Le code de sortie vaut 0 si le critère est atteint. Avec `-- --chrome`, le banc utilise le Google Chrome installé ; avec `-- --tours 3`, il fait trois traversées et la pire compte. On peut aussi ouvrir `http://localhost:4173/?pilote=traversee&bench` après `npm run demo`, dans Chrome ou Safari.

Ce qui a été fait pour tenir ce critère sur un M1 Max :

- **Budgets** : forêt 183 k triangles en détail, canyon 88 k, marche 50 k, lointains de 3 à 6 k. Au pire, environ 320 k triangles sont visibles en même temps, à l'entrée du col.
- **Rendu** : la végétation et les rochers sont instanciés (`EXT_mesh_gpu_instancing`). Un jeu fermé de matériaux communs est préchauffé au démarrage, donc aucun shader n'est compilé pendant la traversée. Il y a une seule carte d'ombre de 2048 px qui suit le visiteur. Le `devicePixelRatio` est plafonné à 1,5.
- **Chargements** : chaque glb fait au plus 1,3 Mo et ne demande qu'un seul ajout à la scène, placé sur sa propre image. Le préchargement commence plusieurs dizaines de mètres avant qu'on en ait besoin.

Ce conteneur ne dispose que d'un rendu logiciel (SwiftShader) : on y mesure environ 9 i/s. Ce chiffre ne dit rien de la machine de référence. Le critère de fluidité reste donc **à valider sur le M1 Max** avec `npm run banc`. Le panneau <kbd>F3</kbd> et `tests/resultats/banc.json` indiquent les chargements les plus lourds et les longues tâches, si quelque chose coince. Si le critère n'est pas atteint, voici les premiers leviers : `&ombre=1024`, `&dpr=1`, puis découper les glb de détail en tuiles chargées sur plusieurs images.

## Limites connues

- Un seul archétype de marche est implémenté (« élément naturel », le col). Les autres (interpolation, architectural, zoom) se replient dessus, et le build le signale.
- Le moteur 0.1 n'accepte que des seuils orientés selon un axe horizontal.
- Le Worker natif n'offre pas de quota CPU par tick ni de déterminisme strict des flottants entre navigateurs. Le rejeu est vérifié sur la même pile (V8). L'interpréteur WASM est prévu après le prototype.
- `gltfpack` (meshopt, KTX2) n'est pas encore dans la chaîne : les glb sont produits sans compression. Ils sont petits (4,4 Mo pour tout le monde), mais la compression viendra avec la phase 2.
