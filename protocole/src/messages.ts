/**
 * Protocole 0.1 — messages échangés entre le sur-moteur (host) et une région.
 * Voir protocole/SPEC.md. Tous les messages sont des objets JSON (clonables).
 */

export const VERSION_PROTOCOLE = '0.1';

export type Vec3 = [number, number, number];

/** Ce que la région sait du visiteur, dans son propre repère. */
export interface VueVisiteur {
  pos: Vec3;
  dir: Vec3;
}

export interface Action {
  type: 'utiliser';
  /** Identifiant d'instance déclarée (MosaiqueInstanceAPI) dans la scène de la région. */
  cible: string;
}

export interface Entrees {
  /** Présent seulement quand le visiteur est dans la région. */
  visiteur?: VueVisiteur;
  actions: Action[];
}

export interface Ambiance {
  heure: number;
  meteo: string;
  saison: string;
}

export interface Contexte {
  protocole: string;
  graine: number;
  tickHz: number;
  /** Valeurs lisibles déclarées dans manifeste.lit. */
  lectures: Record<string, unknown>;
}

// ---------------------------------------------------------------- host → région

export type MessageVersRegion =
  | { t: 'init'; manifeste: ManifesteMinimal; etat: unknown | null; contexte: Contexte }
  | { t: 'tick'; n: number; dt: number; entrees: Entrees }
  | { t: 'entree'; seuil: string; visiteur: VueVisiteur }
  | { t: 'sortie'; seuil: string }
  | { t: 'evenement'; nom: string; donnees: unknown; source: string }
  | { t: 'ambiance'; ambiance: Ambiance }
  | { t: 'suspendre' };

// ---------------------------------------------------------------- région → host

export type Commande =
  | { op: 'definir'; cible: string; propriete: ProprieteInstance; valeur: unknown }
  | { op: 'animer'; cible: string; animation: Animation }
  | { op: 'creer'; id: string; modele: string; position: Vec3; rotation?: Vec3; echelle?: number }
  | { op: 'supprimer'; id: string };

export type ProprieteInstance = 'visible' | 'position' | 'rotation' | 'echelle' | 'emission';

/** Animations déclaratives, interprétées par le host à chaque image (aucun code de région par image). */
export type Animation =
  | {
      type: 'cles';
      propriete: 'position' | 'rotation' | 'echelle' | 'emission';
      /** [temps en secondes, valeur] ; valeur scalaire ou Vec3 selon la propriété. */
      cles: Array<[number, number | Vec3]>;
      interpolation?: 'lineaire' | 'douce';
      boucle?: boolean;
      retard?: number;
    }
  | {
      type: 'oscillation';
      propriete: 'rotation' | 'position';
      axe: 0 | 1 | 2;
      amplitude: number;
      frequence: number;
      amortissement: number;
      retard?: number;
    };

export interface EvenementEmis {
  nom: string;
  donnees: unknown;
}

export type MessageVersHote =
  | { t: 'pret'; empreinte: string }
  | {
      t: 'sortie-tick';
      /** Numéro du message traité (tick n, ou -1 pour les autres messages). */
      n: number;
      commandes: Commande[];
      evenements: EvenementEmis[];
      ecritures: Record<string, unknown>;
      empreinte: string;
      journal: string[];
    }
  | { t: 'etat'; etat: unknown; empreinte: string }
  | { t: 'erreur'; message: string };

/** Sous-ensemble du manifeste transmis à la région. */
export interface ManifesteMinimal {
  id: string;
  version: string;
  evenements: { emet: string[]; ecoute: string[] };
  ecrit?: string[];
  parametres?: Record<string, unknown>;
}
