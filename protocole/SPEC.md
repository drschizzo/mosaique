# Protocole 0.1 et manifeste v0

*Statut : brouillon du prototype 1. Le protocole est le contrat entre le sur-moteur (host) et une région. Il doit rester stable longtemps ; le moteur, lui, peut changer souvent.*

## 1. Paquet d'une région

Un dossier de bibliothèque contient :

| Fichier | Rôle | Lu par |
| --- | --- | --- |
| `manifeste.json` | Identité, emprise, budgets, seuils, ambiance, événements, licences ([schéma](schemas/manifeste.schema.json)) | build, host |
| `scene.usda` | Layer USD écrit par l'auteur : structure, instances déclarées, seuils typés, éléments interactifs | build |
| `generateur.py` (facultatif) | Code procédural exécuté au build, qui produit la géométrie statique | build (sandbox CI) |
| `comportement.ts` | Comportement, exécuté dans un Worker | host (Worker) |

Le dossier ne référence rien en dehors de lui-même, sauf le moteur (`@mosaique/moteur`, `mosaique_moteur`). Deux régions ne se voient jamais.

### Repère

- Mètres, Y vers le haut (USD `upAxis = "Y"`, `metersPerUnit = 1`).
- L'emprise `taille = [x, y, z]` est centrée en X et Z sur l'origine de la région.
- Chaque région a son propre repère. Il n'existe pas de repère global : le host place les nœuds les uns par rapport aux autres en suivant le graphe (voir §5).

### Seuil de bordure

Le descripteur complet est dans le manifeste ([schéma](schemas/seuil.schema.json)) ; la scène porte un prim typé `MosaiqueSeuil` de même `mosaique:id`, placé en `pose.pos`. Le build vérifie la cohérence des deux.

Contraintes du moteur 0.1 (vérifiées au build) :

- `pose.pos` est sur le bord de l'emprise, `pose.dir` est l'un des quatre axes horizontaux et pointe vers l'extérieur.
- Le terrain de la région respecte `profil` sur sa bordure : à chaque échantillon du profil, la hauteur du terrain vaut `pose.pos[1] + hauteurs[i]` (tolérance 1 cm). Une marche qui reprend le même profil se raccorde donc sans couture, quelle que soit la région en face.
- Le seuil est atteignable à pied depuis `depart` (pente maximale 40°).

Un seuil est une API publique : le supprimer ou changer son genre impose une version majeure de la région. Changer l'intérieur de la région sans toucher à ses seuils ne change aucune marche.

### Schémas USD

Le fichier [`usd/generatedSchema.usda`](usd/generatedSchema.usda) déclare trois schémas codeless, enregistrés au build via `PXR_PLUGINPATH_NAME` :

- `MosaiqueSeuil` (typé, dérive de `Xform`) : `mosaique:id`, `mosaique:genre`, `mosaique:largeur`, `mosaique:dir`.
- `MosaiqueInstanceAPI` (API appliquée) : `mosaique:instance:id`. Seules les instances déclarées ainsi sont adressables par les commandes.
- `MosaiqueInteractifAPI` (API appliquée) : `mosaique:interactif:action`, `portee`, `libelle`. Le visiteur peut les utiliser ; la région reçoit l'action dans les entrées du tick.

Les collisions sont décrites avec `UsdPhysics.CollisionAPI`. Les matériaux sont liés par nom à l'un des matériaux communs du moteur (`/Materiaux/<nom>`).

## 2. Cycle de vie d'une région

```
             (préchauffage, avant le seuil)
  [absente] ──init──▶ [active] ──tick/entree/sortie/evenement/ambiance──▶ [active]
                         │
                         └─suspendre──▶ [suspendue : état conservé par le host]
```

1. Le host crée un Worker dès que la région entre dans le voisinage de streaming (au plus tard quand le visiteur entre dans la marche qui y mène).
2. `init` porte l'état sauvegardé, s'il existe. La région répond `pret`, puis rejoue son état sous forme de commandes (`demarrer`).
3. Le host livre ensuite les événements publics survenus pendant que la région était absente, dans l'ordre du journal.
4. `tick` arrive à fréquence fixe (`tickHz`, 30 par défaut) tant que la région est active, que le visiteur y soit ou non.
5. Passation : quand le visiteur quitte la région par un seuil, elle reçoit `sortie(seuil)` ; quand il entre, `entree(seuil, visiteur)`. Dans une marche, aucun code d'auteur n'a autorité.
6. `suspendre` : la région renvoie son état (`etat`) ; le host termine le Worker et garde l'état pour le prochain `init`.

## 3. Messages

Les types font foi : [`src/messages.ts`](src/messages.ts).

### Host → région

| Message | Contenu |
| --- | --- |
| `init` | `manifeste` (sous-ensemble), `etat` (ou `null`), `contexte` : `protocole`, `graine`, `tickHz`, `lectures` |
| `tick` | `n` (numéro), `dt` (fixe), `entrees` : `visiteur` (pos/dir dans le repère de la région, s'il y est), `actions` |
| `entree` | `seuil`, `visiteur` |
| `sortie` | `seuil` |
| `evenement` | `nom`, `donnees`, `source` (id de la région émettrice) |
| `ambiance` | `heure`, `meteo`, `saison` |
| `suspendre` | — |

Les positions transmises sont arrondies au centimètre, pour que l'enregistrement d'une session soit compact et rejouable.

### Région → host

| Message | Contenu |
| --- | --- |
| `pret` | `empreinte` de l'état initial |
| `sortie-tick` | réponse à chaque message : `commandes`, `evenements`, `ecritures`, `empreinte`, `journal` |
| `etat` | réponse à `suspendre` : état complet et empreinte |
| `erreur` | message ; le host compte les erreurs et suspend une région qui en produit trop |

### Commandes

Une région ne dessine jamais. Elle agit sur les instances déclarées de sa scène :

- `definir(cible, propriete, valeur)` avec `propriete` ∈ `visible`, `position`, `rotation`, `echelle`, `emission`.
- `animer(cible, animation)` : animation déclarative interprétée par le host à chaque image.
  - `cles` : pistes de clés `[t, valeur]`, interpolation linéaire ou douce, boucle, retard.
  - `oscillation` : oscillation amortie sur un axe (amplitude, fréquence, amortissement), pour les ressorts, cloches, balanciers.
- `creer(id, modele, position, rotation?, echelle?)` : nouvelle instance d'un modèle déclaré dans la scène ; `supprimer(id)`.

### Événements et état

- Une région n'émet que les événements listés dans `evenements.emet` et ne reçoit que ceux de `evenements.ecoute`. Le host vérifie les deux côtés.
- Les écritures d'état se font dans l'espace de noms déclaré (`ecrit`, motifs `prefixe.*`).
- Le host tient un journal ordonné des événements publics ; une région absente les reçoit à son démarrage.

## 4. Déterminisme et sandbox

- Tick fixe ; le temps vient de `ctx.tick` et `ctx.temps`, jamais d'une horloge.
- Le hasard vient de `ctx.alea()`, seedé par `contexte.graine` ; son état fait partie de l'état sauvegardé.
- L'état de la région est un objet JSON ; son empreinte est calculée sur le JSON canonique (clés triées).
- Rejouer la même suite de messages donne les mêmes commandes et la même empreinte (vérifié par `npm run test:rejeu`).
- Dans le Worker, le host retire `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `importScripts`, `indexedDB`, `caches`, `BroadcastChannel` et les constructeurs de Workers, et rend `Math.random`, `Date.now` et `performance.now` inutilisables. Le build refuse `eval`, `Function(`, `import(` et toute adresse réseau dans le code d'une région. Ce n'est pas encore une vraie sandbox : l'interpréteur WASM (QuickJS ou Luau) est prévu après le prototype 1.
- Budgets : `msParTick` est mesuré par le host ; une région qui le dépasse durablement est signalée, puis suspendue. `triangles` est vérifié au build.

## 5. Graphe, ports et placement

Le build produit `monde.json` : des nœuds (régions, marches, terra incognita) et des arêtes qui relient deux ports. Un port est un seuil de région ou une extrémité de marche : une position au sol et une direction sortante, dans le repère du nœud.

Placer le nœud B contre le nœud A le long d'une arête revient à faire coïncider leurs ports, directions opposées (rotation autour de Y, puis translation). Le host place le voisinage du visiteur par un parcours en largeur depuis le nœud courant, qui sert d'origine. Quand le visiteur change de nœud, l'origine change avec lui : le monde reste localement euclidien, sans repère global.

## 6. Versions

- Protocole : `0.1`. Le host refuse une région dont `protocole` n'est pas reconnu.
- Moteur : `0.1.0` (`moteur/src/index.ts`, `moteur/py/mosaique_moteur/__init__.py`).
- Manifeste : v0 (ce document).
