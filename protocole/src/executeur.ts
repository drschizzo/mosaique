/**
 * Exécuteur de référence d'une région (côté région du protocole 0.1).
 *
 * Il tourne dans le Worker sandbox du navigateur, et aussi dans Node pour le
 * rejeu déterministe : à messages égaux, il produit les mêmes commandes et la
 * même empreinte d'état. Le code de l'auteur ne voit que DefinitionRegion.
 */
import { creerAlea } from './alea';
import { empreinteEtat } from './empreinte';
import type {
  Ambiance,
  Animation,
  Commande,
  EvenementEmis,
  Entrees,
  ManifesteMinimal,
  MessageVersHote,
  MessageVersRegion,
  ProprieteInstance,
  Vec3,
  VueVisiteur,
} from './messages';

/** Ce qu'une région peut faire : produire des commandes, émettre, écrire, tirer au hasard. */
export interface ContexteRegion {
  readonly tick: number;
  readonly temps: number;
  readonly manifeste: ManifesteMinimal;
  alea(): number;
  definir(cible: string, propriete: ProprieteInstance, valeur: unknown): void;
  animer(cible: string, animation: Animation): void;
  creer(id: string, modele: string, position: Vec3, rotation?: Vec3, echelle?: number): void;
  supprimer(id: string): void;
  emettre(nom: string, donnees?: unknown): void;
  ecrire(cle: string, valeur: unknown): void;
  journal(texte: string): void;
}

export interface DefinitionRegion<E = any> {
  etatInitial(ctx: ContexteRegion): E;
  /** Appelé après init (état neuf ou restauré) : rejouer l'état sous forme de commandes. */
  demarrer?(etat: E, ctx: ContexteRegion): void;
  tick?(etat: E, dt: number, entrees: Entrees, ctx: ContexteRegion): void;
  entree?(etat: E, seuil: string, visiteur: VueVisiteur, ctx: ContexteRegion): void;
  sortie?(etat: E, seuil: string, ctx: ContexteRegion): void;
  evenement?(etat: E, nom: string, donnees: unknown, ctx: ContexteRegion): void;
  ambiance?(etat: E, ambiance: Ambiance, ctx: ContexteRegion): void;
}

interface Enveloppe {
  region: unknown;
  alea: number;
  tick: number;
}

export function motifCorrespond(motif: string, cle: string): boolean {
  if (motif.endsWith('.*')) return cle.startsWith(motif.slice(0, -1));
  return motif === cle;
}

export function creerExecuteur(def: DefinitionRegion) {
  let manifeste: ManifesteMinimal | null = null;
  let env: Enveloppe | null = null;
  let tickHz = 30;
  const alea = creerAlea(0);
  let commandes: Commande[] = [];
  let evenements: EvenementEmis[] = [];
  let ecritures: Record<string, unknown> = {};
  let journal: string[] = [];

  const ctx: ContexteRegion = {
    get tick() {
      return env ? env.tick : 0;
    },
    get temps() {
      return env ? env.tick / tickHz : 0;
    },
    get manifeste() {
      if (!manifeste) throw new Error('région non initialisée');
      return manifeste;
    },
    alea: () => alea.suivant(),
    definir: (cible, propriete, valeur) => void commandes.push({ op: 'definir', cible, propriete, valeur }),
    animer: (cible, animation) => void commandes.push({ op: 'animer', cible, animation }),
    creer: (id, modele, position, rotation, echelle) =>
      void commandes.push({ op: 'creer', id, modele, position, rotation, echelle }),
    supprimer: (id) => void commandes.push({ op: 'supprimer', id }),
    emettre(nom, donnees = null) {
      if (!manifeste!.evenements.emet.includes(nom)) throw new Error(`événement non déclaré dans manifeste.evenements.emet : ${nom}`);
      evenements.push({ nom, donnees });
    },
    ecrire(cle, valeur) {
      const permis = manifeste!.ecrit ?? [];
      if (!permis.some((m) => motifCorrespond(m, cle))) throw new Error(`écriture hors de l'espace de noms déclaré : ${cle}`);
      ecritures[cle] = valeur;
    },
    journal: (texte) => void journal.push(String(texte)),
  };

  function vider(n: number): MessageVersHote {
    env!.alea = alea.etat();
    const sortie: MessageVersHote = {
      t: 'sortie-tick',
      n,
      commandes,
      evenements,
      ecritures,
      empreinte: empreinteEtat(env),
      journal,
    };
    commandes = [];
    evenements = [];
    ecritures = {};
    journal = [];
    return sortie;
  }

  function traiter(msg: MessageVersRegion): MessageVersHote[] {
    try {
      if (msg.t === 'init') {
        manifeste = msg.manifeste;
        tickHz = msg.contexte.tickHz;
        const sauve = msg.etat as Enveloppe | null;
        if (sauve) {
          env = structuredCloneJson(sauve);
          alea.restaurer(env.alea);
        } else {
          alea.restaurer(msg.contexte.graine);
          env = { region: null, alea: msg.contexte.graine, tick: 0 };
          env.region = def.etatInitial(ctx);
        }
        def.demarrer?.(env.region, ctx);
        const s = vider(-1);
        return [{ t: 'pret', empreinte: (s as any).empreinte }, s];
      }
      if (!env) throw new Error(`message ${msg.t} reçu avant init`);
      switch (msg.t) {
        case 'tick':
          env.tick = msg.n;
          def.tick?.(env.region, msg.dt, msg.entrees, ctx);
          return [vider(msg.n)];
        case 'entree':
          def.entree?.(env.region, msg.seuil, msg.visiteur, ctx);
          return [vider(-1)];
        case 'sortie':
          def.sortie?.(env.region, msg.seuil, ctx);
          return [vider(-1)];
        case 'evenement':
          if (manifeste!.evenements.ecoute.includes(msg.nom)) def.evenement?.(env.region, msg.nom, msg.donnees, ctx);
          return [vider(-1)];
        case 'ambiance':
          def.ambiance?.(env.region, msg.ambiance, ctx);
          return [vider(-1)];
        case 'suspendre':
          env.alea = alea.etat();
          return [{ t: 'etat', etat: structuredCloneJson(env), empreinte: empreinteEtat(env) }];
      }
    } catch (e) {
      commandes = [];
      evenements = [];
      ecritures = {};
      return [{ t: 'erreur', message: e instanceof Error ? e.message : String(e) }];
    }
  }

  return { traiter, empreinte: () => (env ? empreinteEtat({ ...env, alea: alea.etat() }) : '') };
}

function structuredCloneJson<T>(v: T): T {
  return JSON.parse(JSON.stringify(v));
}
