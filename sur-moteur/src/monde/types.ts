/** Format de monde.json produit par le build (mosaique-monde/0.1). */
export type Vec3 = [number, number, number];

export interface Port {
  pos: Vec3;
  dir: Vec3;
  genre: string;
  largeur: number;
  descripteur?: { lumiere?: { heure: string; valeur?: number; palette?: string[] } };
}

export interface Fichier {
  chemin: string;
  sha256: string;
  octets: number;
}

export interface Interactif {
  id: string;
  position: Vec3;
  action: 'utiliser';
  portee: number;
  libelle: string;
}

export interface NoeudMonde {
  id: string;
  type: 'region' | 'marche' | 'terra';
  nom: string;
  zone: [number, number][];
  sol: { origine: [number, number]; pas: number; dims: [number, number]; fichier: string };
  obstacles: [number, number, number][];
  ports: Record<string, Port>;
  chemins: Record<string, Vec3[]>;
  interactifs: Interactif[];
  instances: { id: string; position: Vec3 }[];
  fichiers: Record<string, Fichier>;
  triangles: { detail: number; lointain: number; uniques?: number; budget?: number };
  charge?: { instances: number; tuiles: number; gpuOctets: number };
  // régions
  manifeste?: {
    id: string;
    version: string;
    protocole: string;
    evenements: { emet: string[]; ecoute: string[] };
    ecrit: string[];
    lit: string[];
    parametres: Record<string, unknown>;
    budget: { triangles: number; msParTick: number; memoireMo: number };
  };
  ambiance?: { heure: 'subie' | 'imposee'; valeur?: number; brume?: number };
  depart?: { pos: Vec3; dir: Vec3 };
  auteurs?: string[];
  licence?: { code: string; contenu: string };
  // marches et terra incognita
  archetype?: string;
  ecart?: number;
  longueur?: number;
  /** Abscisse (0..1) au-delà de laquelle la région d'arrivée remplace son lointain. */
  bascule?: number;
  lumiere?: { a: { heure: number | null; brume: number }; b: { heure: number | null; brume: number } };
  invitation?: { region: string; seuil: string; genre: string };
}

export interface Arete {
  a: { noeud: string; port: string };
  b: { noeud: string; port: string };
}

export interface Monde {
  format: string;
  protocole: string;
  atlas: { id: string; version: string };
  graine: number;
  heure: number;
  tickHz: number;
  depart: { region: string };
  noeuds: Record<string, NoeudMonde>;
  aretes: Arete[];
}
