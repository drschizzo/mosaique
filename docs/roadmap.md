# Mosaïque – roadmap de référence

*Version du 14 décembre 2026. Une OASIS ouverte : des mondes hétérogènes, créés par n'importe qui, assemblés automatiquement en un seul.*

## Vision et principes

Le projet construit un univers ouvert, sous licences libres, fait de mondes créés par n'importe qui et assemblés en un tout où l'on passe d'un monde à l'autre en marchant, sans écran de chargement ni menu. La référence est l'OASIS de Ready Player One, sans casque ni économie.

Chaque créateur utilise une skill et un moteur générique pour produire une région. Un sur-moteur assemble ces régions : il ne se contente pas de les lister comme une bibliothèque, il les raccorde dans l'espace, partage le visiteur, l'ambiance, l'état et les objets.

**Ce qui distingue le projet des plateformes existantes**

- Roblox et Fortnite unifient l'identité, le social et l'économie, mais chaque expérience reste un serveur isolé derrière un écran de chargement. Ici, la continuité spatiale est l'objectif central.
- Le projet est ouvert de bout en bout : code libre, contenu en Creative Commons, bibliothèques fédérées. Personne ne possède le monde.
- La création passe par une skill d'IA qui documente, construit et se relit. C'est ce qui rend « n'importe qui peut créer » compatible avec une qualité élevée.

**Principes directeurs**

1. **Le sur-moteur possède le rendu, le visiteur et les frontières.** Les auteurs possèdent l'intérieur de leur région et rien d'autre.
2. **Contrat plutôt qu'isolation.** Chaque région tourne dans une sandbox et parle au sur-moteur par une API étroite et déclarée.
3. **Déclaratif d'abord.** Le sur-moteur raisonne sur une région à partir de son manifeste et de sa géométrie, sans exécuter son code.
4. **Génération à la construction, comportement à l'exécution.** Le code procédural produit de la géométrie statique au build ; seul le comportement tourne en direct.
5. **Reproductibilité.** Versions figées, empreintes, rejeu déterministe : une région publiée rend toujours la même chose.
6. **Cohérence par la contrainte.** Un système de matériaux et une direction artistique imposés par le moteur font la cohérence visuelle, pas la bonne volonté des auteurs.
7. **Localement euclidien, globalement un graphe.** Le monde est cohérent autour du visiteur ; dans l'ensemble, c'est un graphe de régions reliées par des marches.

## Décisions actées et hors périmètre

Sept décisions structurantes ont été prises pendant la session du 14 décembre 2026. Les remettre en cause demanderait de revoir l'architecture.

| Sujet | Décision | Raison principale |
| --- | --- | --- |
| Point de départ | Nouveau projet, sans reprise du code des prototypes de dioramas | Les dépôts existants servent seulement d'illustration de l'organisation atelier / bibliothèque |
| Propriété du rendu | Option B : le sur-moteur possède le renderer, le code des régions tourne dans un Worker sans DOM ni WebGL | Seule option qui permet plusieurs mondes dans une même image et des transitions sans couture |
| Transitions | Passage d'un monde à l'autre en se déplaçant, sans chargement visible | C'est ce qui distingue le projet d'une galerie ou d'un lanceur |
| Topologie | Le monde est un graphe de régions reliées par des marches, localement euclidien | Évite tout placement global ; ajouter une région ne déplace jamais les autres |
| Formats | USD pour décrire et composer, glTF pour livrer au navigateur | USD apporte la composition par layers ; glTF reste le meilleur format de diffusion web |
| Cohérence | Cinq niveaux : navigation, échelle, ambiance, état et événements, objets | Peuvent s'ajouter un par un |
| Ouverture | Code libre, contenu en Creative Commons, bibliothèques fédérées | Personne ne possède le monde |

**Hors périmètre pour l'instant**

- Réalité virtuelle et haptique.
- Économie, monnaie, rémunération des créateurs.
- Multijoueur : le modèle d'état (déterministe, piloté par événements) le prépare, mais il n'est pas développé dans les premières phases.
- Génération de contenu par IA pendant l'exécution : toute génération se fait à la construction, puis est relue et figée.

## Architecture de référence

Le système a trois étages : la publication (bibliothèques et atlas), la construction (CI qui compose et pré-calcule tout) et l'exécution (un client où le sur-moteur dessine et où les régions ne font que réagir).

```mermaid
flowchart TB
  subgraph pub[Publication]
    B["Bibliothèques (dépôts git)<br/>régions et pièces, relues en PR"]
    A["Atlas<br/>liaisons entre seuils, choix des marches"]
  end
  C["Construction (CI)<br/>générateurs · composition USD · contrats<br/>marches, lointains, navmesh · chunks glTF + JSON"]
  subgraph client[Client navigateur]
    H["Sur-moteur (host)<br/>renderer three.js, seul à dessiner<br/>visiteur, caméra, entrées<br/>streaming guidé par le graphe<br/>marches, lumière et ciel<br/>état, événements, besace"]
    WA["Worker région A<br/>comportement seulement"]
    WB["Worker région B<br/>préchauffé avant l'entrée"]
  end
  B --> C
  A --> C
  C -- chunks streamés --> H
  H <-- protocole --> WA
  H <-- protocole --> WB
```

Les régions envoient des commandes de scène et des événements ; elles ne dessinent jamais elles-mêmes.

Le sur-moteur est le seul à posséder le rendu, le visiteur et les frontières. Chaque région active a son Worker isolé, qui parle au host uniquement par le protocole.

- **Publication** : des dépôts git contiennent les régions et les pièces ; un atlas décrit les liaisons entre seuils et les marches.
- **Construction** : tout ce qui dépend de plusieurs régions (marches, raccords, lointains, éclairage) est calculé ici, une fois, de façon reproductible.
- **Exécution** : le client streame les chunks selon la position du visiteur dans le graphe, démarre les Workers avant l'arrivée et orchestre la passation entre régions.

## Le contrat d'une région

Une région publiée est un paquet de quatre éléments : un manifeste, une scène USD, du code de comportement et des assets. Le sur-moteur ne lit que le manifeste et la scène pour l'assembler ; le code ne tourne qu'au moment où le visiteur est proche.

**Contenu d'un paquet**

| Élément | Format | Rôle |
| --- | --- | --- |
| Manifeste | JSON validé par schéma | Identité, versions, emprise, budgets, seuils, ambiance, état lu et écrit, événements, pièces fournies et acceptées, licences |
| Scène | Layer `.usda` (texte) | Structure, géométrie générée au build, seuils comme prims typés, physique (UsdPhysics), matériaux (MaterialX) |
| Comportement | Module JS ou Luau exécuté dans un Worker | Réagit aux entrées, au temps et aux événements ; ne touche jamais au rendu directement |
| Générateur (facultatif) | Module exécuté au build | Code procédural qui produit la géométrie statique de la scène |
| Assets | glTF, textures KTX2 | Références depuis la scène, résolues par un resolver verrouillé |

**Exemple de manifeste**

```json
{
  "id": "machu-picchu",
  "version": "1.0.0",
  "protocole": "1.0",
  "moteur": "0.3.0",
  "emprise": { "taille": [120, 40, 90], "budget": { "triangles": 300000, "msParTick": 2, "memoireMo": 64 } },
  "seuils": ["chemin-inca", "envol"],
  "ambiance": { "heure": "imposee", "meteo": "subie" },
  "lit": ["monde.heure", "visiteur.besace"],
  "ecrit": ["machu-picchu.*"],
  "evenements": { "emet": ["solstice.vu"], "ecoute": ["monde.eclipse"] },
  "pieces": { "fournit": ["condor"], "accepte": ["Source.Lumiere", "Animal.Volant"] },
  "licence": { "code": "MIT", "contenu": "CC-BY-SA-4.0" },
  "auteurs": ["drschizzo"],
  "deriveDe": null
}
```

**API du Worker (protocole 1.0, esquisse)**

- Entrées vers la région : `init(manifeste, etatSauvegarde, contexte)`, `tick(dt, entrees)`, `entree(seuil, visiteur)`, `sortie(seuil)`, `evenement(nom, donnees)`, `ambiance(heure, meteo, saison)`.
- Sorties vers le sur-moteur : commandes sur le graphe de scène (créer, déplacer, animer, masquer une instance déclarée dans la scène), lancement d'animations déclaratives (pistes, ressorts, timelines interprétées par le host), écriture d'état dans son espace de noms, émission d'événements, dépôt d'une pièce dans la besace.
- Tick fixe, aléatoire seedé fourni par le host, état = réduction des entrées : le rejeu donne toujours le même résultat.

**Protocole et moteur sont versionnés séparément**

- Le **moteur** est la bibliothèque d'écriture utilisée par les auteurs (primitives, générateurs, helpers). Il peut avoir beaucoup de versions figées, chacune identifiée par une empreinte.
- Le **protocole** est le contrat host ↔ région. Il a très peu de versions et doit rester stable des années. Le sur-moteur fait tourner des régions écrites avec des moteurs différents, mais ne parle qu'un ou deux protocoles.
- Un **seuil est une API publique** : le supprimer ou changer son genre impose une version majeure de la région.

## Les cinq niveaux de cohérence

Un tout cohérent se construit en cinq couches, ajoutées dans cet ordre. Chacune fonctionne sans les suivantes.

| Niveau | Mécanisme | Qui décide | Phase |
| --- | --- | --- | --- |
| 1. Navigation | Seuils typés en bordure, reliés par des marches que l'on traverse à pied | L'atlas relie, les auteurs déclarent | 1 |
| 2. Échelle | Chaque région garde son échelle ; la marche fait varier la taille du visiteur (vitesse, caméra, physique) | L'auteur déclare, le sur-moteur transitionne | 2 |
| 3. Ambiance | Heure, saison, météo injectées par le sur-moteur ; une région peut imposer son moment en le déclarant | Le sur-moteur, sauf exception déclarée | 2 |
| 4. État et événements | Chaque région écrit dans son espace de noms ; communication par événements publics uniquement | Les auteurs, dans leur espace | 3 |
| 5. Objets | Pièces typées par interfaces ; la besace appartient au visiteur ; une région déclare ce qu'elle accepte et ce qu'elle en fait | Les auteurs, via la taxonomie commune | 3 |

**Points de design associés**

- **Cohérence visuelle par la contrainte.** Un système de matériaux commun (MaterialX) et une direction artistique imposée par le moteur. La direction artistique précise reste à choisir (voir Questions ouvertes).
- **Imbrication possible.** Pour les grands écarts d'échelle (une cellule, une orbite), la marche peut prendre la forme d'un zoom : on se penche sur une maquette et on y entre.
- **Objet non accepté.** Il reste dans la besace, ou devient décoratif. Sans économie ni compétition, l'équilibrage n'est pas un enjeu : la règle peut être permissive.
- **Les entités ne voyagent pas.** Seuls le visiteur et sa besace traversent les frontières. Un PNJ ou un animal reste dans sa région.

## Frontières entre régions

Un auteur ne contrôle que l'intérieur de sa région. La bande entre deux régions, la marche, appartient à l'atlas : le sur-moteur la construit au build à partir des deux seuils qu'elle relie.

### Topologie : un graphe, pas une carte

- Les régions sont les nœuds, les marches les arêtes.
- Le monde est **localement euclidien** : sur la distance de vue, tout est cohérent et l'on voit le voisin au bout du chemin.
- Il est **globalement non euclidien** : six voisins d'une même région peuvent se chevaucher dans l'espace, à condition de ne jamais être visibles ensemble. Les marches masquent par leur forme (col, virage, forêt dense, brume).
- On renonce à une carte à vol d'oiseau. En échange, il n'y a aucun placement global à calculer et chaque frontière reste un problème local.

### Le seuil de bordure

```json
{
  "id": "chemin-inca",
  "genre": "sentier",
  "pose": { "pos": [-40, 12.5, 8], "dir": [-1, 0, 0], "largeur": 3 },
  "profil": "heightfield-bord.exr",
  "sol": ["roche", "herbe-rase"],
  "vegetation": ["broussaille", "arbre-nuage"],
  "lumiere": { "heure": "imposee", "valeur": "aube", "palette": ["#f2c48a", "#5a7a8c"] },
  "echelle": 1.0,
  "epoque": "precolombien",
  "tags": ["montagne", "andes", "altitude"],
  "lointain": "imposteur-ouest.glb"
}
```

- **Le genre** (sentier, route, rivière, porte, couloir, ciel, eau) détermine la compatibilité : un sentier se raccorde à un sentier, une route ou une porte, une rivière jamais à un couloir.
- **Le lointain** est une version très allégée de la région vue de l'extérieur (silhouette, panorama, cartes), produite au build.

### Les marches : un archétype selon l'écart

Le sur-moteur compare les descripteurs des deux seuils et en tire une distance, qui choisit la stratégie et la longueur de la marche.

| Écart | Stratégie | Exemple |
| --- | --- | --- |
| Faible | Interpolation : terrains mélangés par SDF, matières en fondu, végétation mélangée par dithering | deux régions de montagne |
| Moyen | Élément naturel : col, gorge, forêt dense, brume, rivière à traverser | forêt tempérée vers steppe |
| Fort | Transition architecturale : porte, tunnel, pont, escalier, ascenseur, gare | Machu Picchu vers l'Exposition de 1889 |
| Changement d'échelle | Zoom : le visiteur rétrécit ou grandit en avançant | entrer dans une cellule |

- **Lumière et ciel** forment un champ spatial géré par le sur-moteur : un dôme global dont les paramètres varient avec la position, et une heure qui glisse le long de la marche si une région impose la sienne.
- **Trois producteurs de marches**, cumulables : un générateur procédural (interpolation), la skill « relier » (écarts moyens et forts, au build, relue puis figée), et des humains, car une marche est une petite région d'un type particulier.

### Exécution

- **Le streaming suit le graphe.** À l'approche d'un seuil, on charge la marche, puis la région suivante, et on démarre son Worker avant que le visiteur y entre.
- **La passation est explicite** : `sortie(chemin-inca)` vers A, `entree(sentier-est, visiteur)` vers B. Dans la marche, aucun code d'auteur ne tourne ; le sur-moteur a l'autorité.
- **La physique de la marche** (collisions, navmesh) est produite au build, comme sa géométrie.

### Évolution

- **Seuils libres.** Une région déclare plus de seuils qu'elle n'a de voisins. Un seuil non relié se termine en terra incognita (brume, chemin qui s'efface), comme un lien rouge de Wikipédia : une invitation visible à créer la suite.
- **Les marches appartiennent à l'atlas.** Deux atlas peuvent relier les mêmes régions différemment.
- **Mise à jour d'une région.** Changement mineur d'un seuil : les marches concernées sont régénérées. Seuil supprimé : la marche devient un cul-de-sac en attendant une nouvelle liaison. L'adjacence ne change jamais toute seule.

## Formats : USD pour composer, glTF pour livrer

USD sert à décrire et assembler le monde au build ; le navigateur reçoit du glTF optimisé et un graphe de scène compact. La valeur de USD est la composition, pas le rendu.

**Correspondance entre USD et nos concepts**

| Concept du projet | Mécanisme USD |
| --- | --- |
| Le monde assemblé | Un stage composé ; chaque région est un layer référencé sous `/Monde/Regions/<id>` |
| Streaming des régions | Payloads chargés et déchargés selon la position du visiteur |
| Ajustements du sur-moteur sans toucher à l'œuvre | Layer plus fort (ordre LIVRPS) : éclairage, raccord de terrain, désactivation |
| Remix et filiation | Un layer posé sur l'original |
| Variantes d'un objet (détail, ambiance, contexte) | Variant sets |
| Interfaces des pièces, seuils | API schemas appliqués, schémas personnalisés |
| Collisions, corps rigides | UsdPhysics |
| Système de matériaux commun | MaterialX |
| Relecture en pull request, écriture par une skill | Format texte `.usda` |

**Limites retenues**

- USD décrit des scènes, pas des comportements : le gameplay reste dans le code des Workers.
- Le runtime WASM existe (build officiel depuis OpenUSD 26.03, runtime maintenu par Needle avec un delegate Hydra pour three.js) mais il pèse plusieurs mégaoctets et exige l'isolation cross-origin (COOP/COEP), qui interfère avec la sandbox et certains hébergements statiques.
- Les références d'assets doivent passer par un resolver verrouillé qui n'accepte que les origines du projet.

**Pipeline**

1. **Création** : chaque région publie son manifeste, son layer `.usda`, ses assets et son code.
2. **Construction (CI)** : exécution des générateurs ; composition du stage complet ; vérification des contrats ; calcul de ce qui dépend du voisinage (marches, raccords de terrain, navmesh, niveaux de détail, lointains, éclairage précalculé) ; découpage en chunks de streaming (glTF meshopt/KTX2 + graphe de scène JSON + manifestes).
3. **Exécution** : client three.js léger qui streame les chunks, et Workers qui exécutent les comportements. Pas de USD dans le navigateur au départ ; un éditeur en ligne pourra l'utiliser plus tard.

## Sécurité et sandbox

Le code des auteurs n'est jamais digne de confiance : il tourne isolé, mesuré et sans accès au monde extérieur, et toute publication passe par des contrôles automatiques puis une relecture humaine.

**Isolation à l'exécution**

- Un Worker par région active, sans DOM, sans WebGL, sans réseau, sans stockage. Seul canal : les messages du protocole.
- Pour aller plus loin (déterminisme strict, quota CPU par tick, coupure d'une boucle infinie) : interpréteur QuickJS ou Luau compilé en WASM à l'intérieur du Worker. À décider après le prototype 1.
- Budgets déclarés dans le manifeste (triangles, mémoire, millisecondes par tick) et appliqués par le host : une région qui les dépasse est dégradée puis suspendue.
- Les générateurs exécutés au build tournent dans la même sandbox, en CI, avec un temps limité.

**Contrôles à la publication**

- Manifeste valide selon le schéma ; moteur et protocole connus ; versions figées intactes (empreinte sha256).
- Liste blanche d'imports ; ni `eval`, ni réseau, ni adresse externe ; tailles maximales de code et d'assets.
- Toutes les références USD résolues dans le paquet ou dans les bibliothèques autorisées.
- Tests de conformité (voir Skills) : seuils atteignables, sorties possibles, pas de blocage, budgets tenus, rejeu déterministe.
- Pull request : un auteur ne touche que son dossier ; les outils de contrôle sont pris dans la branche principale, jamais dans la PR ; relecture humaine avant fusion.

**Contenu et personnes**

- Pas de multijoueur dans les premières phases, donc pas de chat ni de harcèlement à modérer en direct. Le sujet reviendra avec la phase multijoueur (bulle d'espace personnel, signalement, protection des mineurs).
- La relecture humaine porte aussi sur le contenu : droits d'auteur, licences, contenus inappropriés.

## Les skills

Trois skills distinctes couvrent la création, l'extraction d'objets et la liaison entre régions. Elles s'appuient toutes sur le même outillage en ligne de commande et sur la boucle « construire, se relire, corriger ».

| Skill | Utilisée par | Produit | Contrôles automatiques |
| --- | --- | --- | --- |
| Créer une région | N'importe quel créateur | Manifeste, layer `.usda`, générateur, code de comportement, assets, au moins deux seuils | Schéma, budgets, rejeu déterministe, chaque seuil atteignable, sortie toujours possible, bot qui joue au hasard sans blocage, captures pour se relire |
| Extraire des pièces | Créateurs | Objets autonomes (asset USD + glTF + fiche + interfaces implémentées) | Autonomie du fichier, interfaces connues de la taxonomie, taille |
| Relier | Curateurs d'un atlas | Propositions de liaisons entre seuils libres, marches d'écart moyen ou fort | Compatibilité des genres, masquage de la vue (pas deux voisins visibles en même temps), continuité du sol et de la lumière, rejeu de la traversée |

**Règles communes**

- Tout ce qu'une skill génère l'est au build, puis relu et figé. Rien n'est généré pendant l'exécution.
- Une skill se documente avant de construire (sources pour un lieu réel, cohérence pour une fiction) et ne reproduit pas d'univers protégé par le droit d'auteur.
- Une skill se relit sur images : captures depuis chaque seuil, depuis le centre, et pendant une traversée scriptée.
- Le format `.usda` étant du texte, une skill peut le lire et l'écrire directement : c'est un argument fort pour USD.

## Ouverture : licences, attribution, fédération

Le projet est ouvert à tous les niveaux : code libre, contenu en Creative Commons, et aucune instance centrale obligatoire.

**Licences**

- Code (moteur, sur-moteur, outils, code des régions) : MIT ou Apache 2.0.
- Contenu (scènes, assets, textes) : CC0, CC BY ou CC BY-SA.
- NC et ND sont exclues : elles bloquent le remix et l'assemblage, qui sont le cœur du projet.
- Le manifeste porte les deux licences séparément. À faire valider par un juriste si le projet prend de l'ampleur, notamment la compatibilité BY-SA dans un monde assemblé.

**Attribution dans le monde**

- Chaque région, marche et pièce a un colophon consultable sur place : auteurs, licences, sources.
- Les remix gardent leur filiation (`deriveDe`), visible dans le colophon et préservée par la structure en layers USD.

**Fédération**

- Une **bibliothèque** est un dépôt git avec sa propre relecture : elle contient des régions et des pièces.
- Un **atlas** est un manifeste qui référence une ou plusieurs bibliothèques et décrit les liaisons et les marches. N'importe qui peut publier un atlas qui combine les bibliothèques qu'il juge fiables, comme un registre de paquets.
- Une même région peut appartenir à plusieurs atlas, avec des voisins différents dans chacun (« voyage dans le temps », « tour du monde »).

**Gouvernance**

- Se rattacher au seuil libre d'une autre région demande l'accord des curateurs de l'atlas (à confirmer : ou de l'auteur de la région).
- La taxonomie commune (genres de seuils, sols, biomes, époques, interfaces d'objets) est un vocabulaire versionné, extensible par espaces de noms. Sa gouvernance est l'enjeu le plus politique du projet.

## Roadmap par phases

Le projet avance en six phases. On ne passe à la suivante que lorsque la porte, un critère vérifiable, est franchie. Les phases ne sont pas datées : la durée de la phase 1 servira d'étalon pour estimer les suivantes.

```mermaid
flowchart TB
  P0["Phase 0 · Fondations<br/>protocole 0.1, schéma du manifeste et du seuil, monorepo<br/>chaîne de build : scène USD vers chunks glTF + JSON"]
  P1["Phase 1 · Prototype 1 : deux régions et une marche<br/>marche générée, streaming, passation entre Workers<br/>lumière en champ, événement inter-régions, terra incognita"]
  P2["Phase 2 · Un monde de régions<br/>atlas en graphe, quatre archétypes de marches, lointains, zoom d'échelle<br/>skill « créer une région » v1, ambiance injectée"]
  P3["Phase 3 · Un monde partagé<br/>état par espaces de noms, sauvegarde, besace et pièces typées<br/>taxonomie v1, skill « extraire des pièces », sandbox WASM"]
  P4["Phase 4 · Un monde ouvert<br/>publication par PR et CI, bibliothèques fédérées, atlas multiples<br/>colophon, skill « relier », marches écrites par des humains"]
  P5["Phase 5 · Au-delà<br/>multijoueur, éditeur web avec USD en WASM, mobile<br/>VR, haptique et économie restent hors périmètre"]
  P0 -- "porte : une région se construit et s'affiche depuis son build" --> P1
  P1 -- "porte : aller-retour A → B → A sans rupture, rejeu déterministe" --> P2
  P2 -- "porte : des régions de plusieurs auteurs parcourues d'un seul tenant" --> P3
  P3 -- "porte : une quête traverse plusieurs régions sans couplage" --> P4
  P4 -- "porte : un atlas publié par un tiers fonctionne avec nos bibliothèques" --> P5
```

Chaque phase ajoute une couche de cohérence : la navigation en phases 1 et 2, l'échelle et l'ambiance en phase 2, l'état, les événements et les objets en phase 3, puis l'ouverture aux autres en phase 4.

## Prototype 1 : deux régions et une marche

Le prototype 1 doit prouver une seule chose : on peut marcher d'une région à une autre, écrites séparément, à travers une marche générée par le sur-moteur, sans chargement visible ni rupture. Tout le reste est reporté.

### Ce qu'il valide

1. Le contrat de bordure : deux seuils déclarés indépendamment suffisent à construire un raccord.
2. La génération d'une marche au build : terrain, matière, végétation, collisions.
3. Le streaming guidé par le graphe et le préchauffage du Worker suivant.
4. La passation `sortie` / `entree` entre deux Workers.
5. La lumière comme champ spatial : l'heure glisse le long de la marche.
6. Le modèle d'exécution option B : le code des régions ne touche jamais au rendu.
7. Le déterminisme : même entrées, même état.

### Contenu

- **Région A, forêt tempérée en plein jour.** Un sentier, un ruisseau, une cloche sur un portique. Sonner la cloche émet l'événement `cloche.sonnee`. Deux seuils : le sentier vers B, et un second seuil laissé libre.
- **Région B, canyon désertique au crépuscule.** Une piste, des balises de pierre. B écoute `cloche.sonnee` et allume ses balises. Un seuil : la piste vers A. B impose son heure (crépuscule).
- **La marche A–B**, générée : écart moyen, donc un col rocheux qui masque la vue. La forêt s'éclaircit, la roche monte, la lumière passe du jour au crépuscule.
- **Le seuil libre** de A se termine en terra incognita : le chemin s'efface dans la brume.
- **Le visiteur** : marche à la première personne, clavier et souris, sur navigateur de bureau. Même échelle dans les deux régions.

Les deux régions sont écrites à la main, dans deux dossiers qui ne se voient pas, comme par deux auteurs différents. La skill « créer une région » n'est pas un prérequis : on peut s'en servir pour l'une des deux, à titre de premier essai.

### Pile technique proposée

| Brique | Choix pour le prototype | Plus tard |
| --- | --- | --- |
| Langage du client | TypeScript | — |
| Rendu | three.js, WebGL2 | WebGPU |
| Sandbox des régions | Web Worker natif, sans DOM ni réseau | QuickJS ou Luau en WASM dans le Worker |
| Scène et composition | Layers `.usda` composés au build avec la bibliothèque Python `usd-core` | Même chose, à plus grande échelle |
| Livraison | glTF (meshopt, KTX2) + graphe de scène JSON | Chargement progressif |
| Matériaux | Un jeu restreint de matériaux communs défini par le moteur | MaterialX |
| Build | Une commande en ligne qui génère, compose, construit la marche et découpe | CI de publication |

### Livrables

- [x] Monorepo : `protocole/`, `moteur/`, `sur-moteur/`, `build/`, `regions/foret/`, `regions/canyon/`, `atlas/proto.json`
- [x] Spécification du protocole 0.1 et schéma du manifeste v0, y compris le seuil de bordure
- [x] Région A et région B
- [x] Générateur de marche v0 (archétype « élément naturel ») et terra incognita
- [x] Client sur-moteur : visiteur, streaming, Workers, passation, champ de lumière, bus d'événements
- [x] Tests automatiques : traversée scriptée A → B → A, rejeu déterministe, budgets
- [x] Une page de démo et une courte vidéo de la traversée

### Critères de réussite

État détaillé, mesures et commandes : [prototype-1.md](prototype-1.md).

- Aller-retour A → B → A sans écran de chargement ni gel perceptible. Seuil proposé à valider sur ta machine de référence : 60 images/s en moyenne, aucune image au-delà de 50 ms pendant la traversée.
- Le Worker de B a démarré avant que le visiteur atteigne son seuil.
- Depuis l'intérieur de A, on ne voit de B que son lointain, et inversement.
- Sonner la cloche dans A allume les balises de B, sans que A et B partagent autre chose que l'événement.
- Le rejeu d'une séquence d'entrées enregistrée donne la même empreinte d'état.
- Deux builds avec les mêmes entrées produisent des fichiers identiques.
- Modifier la région B sans toucher à ses seuils ne demande ni de reconstruire A, ni de modifier la marche à la main.

### Hors du prototype 1

Plus de deux régions, atlas fédérés, changement d'échelle, besace et pièces, état sauvegardé entre sessions, skill « relier », publication par PR, USD dans le navigateur, mobile, multijoueur.

### Jalons, dans l'ordre

1. Spécification du protocole 0.1 et du manifeste ; squelette du monorepo.
2. Client minimal : une région chargée depuis son build, son Worker, le visiteur qui marche.
3. Deuxième région, téléportation brute entre les deux pour valider la passation.
4. Générateur de marche et streaming : la téléportation disparaît.
5. Champ de lumière, événement inter-régions, terra incognita.
6. Tests automatiques, mesures, démo.

## Questions ouvertes et risques

Le risque principal est politique plus que technique : faire accepter une taxonomie commune par des créateurs indépendants. Le prototype 1 ne le traite pas ; il traite le risque technique n°1, la traversée sans couture.

**Questions à trancher**

- [ ] Direction artistique : un style imposé à tout le monde (le plus sûr pour la cohérence), une famille de styles compatibles, ou un style libre par région avec harmonisation dans les marches ?
- [ ] Langage des comportements : JavaScript (écosystème, skills) ou Luau (déterminisme et quotas plus simples) ?
- [ ] Qui maintient la taxonomie (genres de seuils, sols, biomes, époques, interfaces d'objets), et comment l'étendre sans casser l'existant ?
- [ ] Rattachement à un seuil libre : accord des curateurs de l'atlas, de l'auteur de la région, ou des deux ?
- [ ] Les milieux sans bords nets (océan, ciel ouvert) : un type de région « milieu » servant de liant étendu ?
- [ ] Les vues lointaines depuis un sommet : que montrer quand les voisins de voisins se chevaucheraient ? Piste : détail pour le voisinage immédiat, lointains stylisés au-delà.
- [ ] Les « voyageurs » : faut-il autoriser un jour des entités qui traversent les frontières (messager, animal de compagnie) ?

**Risques**

| Risque | Effet | Parade |
| --- | --- | --- |
| Marches générées médiocres | Le monde ressemble à des îles reliées par du remplissage | Archétypes soignés ; marches reprises par la skill « relier » ou par des humains |
| Coût de l'API proxy (option B) | Animations par frame trop limitées pour les auteurs | Animations déclaratives riches interprétées par le host ; mesurer dès le prototype |
| À-coups au streaming | La traversée perd sa magie | Préchargement par le graphe, budgets stricts, marches assez longues |
| Fragilité du tooling USD | Pipeline de build lourd à maintenir | Rester sur le cœur du format (layers, références, payloads, variantes, schémas) |
| Taxonomie bloquée ou anarchique | Interopérabilité impossible | Vocabulaire versionné avec espaces de noms ; noyau petit et stable |
| Qualité très inégale des régions | Cohérence visuelle perdue | Contraintes du moteur, contrôles automatiques, relecture |
| Charge de relecture humaine | Goulot quand les contributions augmentent | Maximum de contrôles automatiques ; bibliothèques fédérées qui répartissent la relecture |
