/** Collisions produites au build : grille de hauteurs, zone praticable, obstacles cylindriques. */
import type { NoeudMonde } from './types';

export class Sol {
  readonly nx: number;
  readonly nz: number;
  readonly x0: number;
  readonly z0: number;
  readonly pas: number;
  readonly zone: [number, number][];
  readonly obstacles: [number, number, number][];
  private grilleObstacles = new Map<number, [number, number, number][]>();

  constructor(noeud: NoeudMonde, readonly h: Float32Array) {
    [this.nx, this.nz] = noeud.sol.dims;
    [this.x0, this.z0] = noeud.sol.origine;
    this.pas = noeud.sol.pas;
    this.zone = noeud.zone;
    this.obstacles = noeud.obstacles;
    for (const o of this.obstacles) {
      const k = this.cle(Math.floor(o[0] / 8), Math.floor(o[1] / 8));
      if (!this.grilleObstacles.has(k)) this.grilleObstacles.set(k, []);
      this.grilleObstacles.get(k)!.push(o);
    }
    if (h.length !== this.nx * this.nz) throw new Error(`sol de ${noeud.id} : ${h.length} hauteurs pour ${this.nx}×${this.nz}`);
  }

  private cle(i: number, j: number) {
    return (i + 4096) * 8192 + (j + 4096);
  }

  hauteur(x: number, z: number): number {
    const fx = Math.min(Math.max((x - this.x0) / this.pas, 0), this.nx - 1.000001);
    const fz = Math.min(Math.max((z - this.z0) / this.pas, 0), this.nz - 1.000001);
    const ix = Math.floor(fx);
    const iz = Math.floor(fz);
    const tx = fx - ix;
    const tz = fz - iz;
    const i = iz * this.nx + ix;
    const a = this.h[i] * (1 - tx) + this.h[i + 1] * tx;
    const b = this.h[i + this.nx] * (1 - tx) + this.h[i + this.nx + 1] * tx;
    return a * (1 - tz) + b * tz;
  }

  /** Le point est-il dans la zone praticable (polygone) ? */
  dans(x: number, z: number): boolean {
    const p = this.zone;
    let dedans = false;
    for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
      const [xi, zi] = p[i];
      const [xj, zj] = p[j];
      if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) dedans = !dedans;
    }
    return dedans;
  }

  /** Repousse le point hors des obstacles (rayon du visiteur inclus). */
  repousser(x: number, z: number, rayon: number): [number, number] {
    const i0 = Math.floor(x / 8);
    const j0 = Math.floor(z / 8);
    for (let i = i0 - 1; i <= i0 + 1; i++)
      for (let j = j0 - 1; j <= j0 + 1; j++) {
        const l = this.grilleObstacles.get(this.cle(i, j));
        if (!l) continue;
        for (const [ox, oz, r] of l) {
          const dx = x - ox;
          const dz = z - oz;
          const d = Math.hypot(dx, dz);
          const min = r + rayon;
          if (d < min && d > 1e-6) {
            x = ox + (dx / d) * min;
            z = oz + (dz / d) * min;
          }
        }
      }
    return [x, z];
  }
}
