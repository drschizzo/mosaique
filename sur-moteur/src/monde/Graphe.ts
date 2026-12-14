/**
 * Le monde est un graphe : localement euclidien, globalement non.
 * Le nœud courant du visiteur sert d'origine ; ses voisins sont placés en
 * faisant coïncider les ports (directions opposées), par parcours en largeur.
 */
import type { Arete, Monde, NoeudMonde, Port, Vec3 } from './types';

/** Placement d'un nœud dans le repère racine : p' = Ry(theta) · p + t. */
export interface Placement {
  theta: number;
  t: Vec3;
}

export const IDENTITE: Placement = { theta: 0, t: [0, 0, 0] };

export function angleDe(v: readonly number[]): number {
  return Math.atan2(v[0], v[2]);
}

export function tournerY(theta: number, p: readonly number[]): Vec3 {
  const c = Math.cos(theta);
  const s = Math.sin(theta);
  return [c * p[0] + s * p[2], p[1], -s * p[0] + c * p[2]];
}

export function appliquer(pl: Placement, p: readonly number[]): Vec3 {
  const r = tournerY(pl.theta, p);
  return [r[0] + pl.t[0], r[1] + pl.t[1], r[2] + pl.t[2]];
}

export function inverser(pl: Placement): Placement {
  const t = tournerY(-pl.theta, pl.t);
  return { theta: -pl.theta, t: [-t[0], -t[1], -t[2]] };
}

export function composer(a: Placement, b: Placement): Placement {
  const t = appliquer(a, b.t);
  return { theta: a.theta + b.theta, t };
}

/** Placement de B dans le repère de A, quand le port pb de B s'accole au port pa de A. */
export function accoler(pa: Port, pb: Port): Placement {
  const theta = angleDe([-pa.dir[0], 0, -pa.dir[2]]) - angleDe(pb.dir);
  const r = tournerY(theta, pb.pos);
  return { theta, t: [pa.pos[0] - r[0], pa.pos[1] - r[1], pa.pos[2] - r[2]] };
}

export interface Voisin {
  noeud: string;
  /** Nombre d'arêtes depuis le nœud courant. */
  distance: number;
  placement: Placement;
  /** Arête par laquelle on l'a atteint (port côté parent, port côté voisin). */
  via?: { parent: string; portParent: string; port: string };
}

export class Graphe {
  readonly voisins = new Map<string, { noeud: string; portIci: string; portLa: string }[]>();

  constructor(readonly monde: Monde) {
    for (const id of Object.keys(monde.noeuds)) this.voisins.set(id, []);
    for (const a of monde.aretes as Arete[]) {
      this.voisins.get(a.a.noeud)!.push({ noeud: a.b.noeud, portIci: a.a.port, portLa: a.b.port });
      this.voisins.get(a.b.noeud)!.push({ noeud: a.a.noeud, portIci: a.b.port, portLa: a.a.port });
    }
  }

  noeud(id: string): NoeudMonde {
    const n = this.monde.noeuds[id];
    if (!n) throw new Error(`nœud inconnu : ${id}`);
    return n;
  }

  /** Placements du voisinage de `racine` jusqu'à `profondeur` arêtes. Le premier placement trouvé l'emporte. */
  placer(racine: string, profondeur: number): Map<string, Voisin> {
    const res = new Map<string, Voisin>([[racine, { noeud: racine, distance: 0, placement: IDENTITE }]]);
    const file = [racine];
    while (file.length) {
      const id = file.shift()!;
      const ici = res.get(id)!;
      if (ici.distance >= profondeur) continue;
      for (const v of this.voisins.get(id) ?? []) {
        if (res.has(v.noeud)) continue;
        const local = accoler(this.noeud(id).ports[v.portIci], this.noeud(v.noeud).ports[v.portLa]);
        res.set(v.noeud, {
          noeud: v.noeud,
          distance: ici.distance + 1,
          placement: composer(ici.placement, local),
          via: { parent: id, portParent: v.portIci, port: v.portLa },
        });
        file.push(v.noeud);
      }
    }
    return res;
  }
}
