/** Le visiteur appartient au sur-moteur : position dans le repère du nœud courant, marche au sol. */
import type { Intention } from './Entrees';

export const HAUTEUR_YEUX = 1.68;
export const RAYON = 0.35;
export const VITESSE_MARCHE = 4.2;
export const VITESSE_COURSE = 8.5;
/** Pente maximale franchissable à la montée (tan 42°). */
export const PENTE_MAX = Math.tan((42 * Math.PI) / 180);

export interface Localisation {
  noeud: string;
  /** Position dans le repère racine (celui du nœud courant). */
  x: number;
  z: number;
  sol: number;
}

/** Ce que le visiteur demande au monde physique. */
export interface MondePhysique {
  /** Nœud praticable contenant le point (repère racine), avec repoussement des obstacles ; null = mur. */
  localiser(x: number, z: number, rayon: number): Localisation | null;
}

export class Visiteur {
  x = 0;
  z = 0;
  pied = 0;
  yaw = 0;
  pitch = 0;
  oeil = 0;
  vitesse = 0;
  distanceParcourue = 0;
  multiplicateur = 1;

  placer(x: number, y: number, z: number, yaw: number) {
    this.x = x;
    this.z = z;
    this.pied = y;
    this.oeil = y + HAUTEUR_YEUX;
    this.yaw = yaw;
  }

  /** Avance d'un pas de temps ; renvoie la localisation finale (nœud courant éventuellement changé). */
  pas(dt: number, i: Intention, monde: MondePhysique, courant: string): Localisation {
    this.yaw += i.dYaw;
    this.pitch = Math.min(1.45, Math.max(-1.45, this.pitch + i.dPitch));
    const v = (i.courir ? VITESSE_COURSE : VITESSE_MARCHE) * this.multiplicateur;
    const n = Math.hypot(i.avant, i.lateral) || 1;
    const fx = -Math.sin(this.yaw);
    const fz = -Math.cos(this.yaw);
    const rx = Math.cos(this.yaw);
    const rz = -Math.sin(this.yaw);
    let vx = ((fx * i.avant + rx * i.lateral) / n) * v;
    let vz = ((fz * i.avant + rz * i.lateral) / n) * v;
    let loc: Localisation = { noeud: courant, x: this.x, z: this.z, sol: this.pied };
    // sous-pas de 0,25 m au plus : pas de traversée de mur à faible fréquence d'image
    const etapes = Math.max(1, Math.ceil((Math.hypot(vx, vz) * dt) / 0.25));
    const h = dt / etapes;
    let parcouru = 0;
    for (let k = 0; k < etapes; k++) {
      const essai = (dx: number, dz: number) => {
        const l = monde.localiser(this.x + dx, this.z + dz, RAYON);
        if (!l) return null;
        const d = Math.hypot(l.x - this.x, l.z - this.z);
        if (d > 1e-6 && (l.sol - this.pied) / d > PENTE_MAX) return null;
        return l;
      };
      const l = essai(vx * h, vz * h) ?? essai(vx * h, 0) ?? essai(0, vz * h);
      if (!l) continue;
      parcouru += Math.hypot(l.x - this.x, l.z - this.z);
      this.x = l.x;
      this.z = l.z;
      this.pied = l.sol;
      loc = l;
    }
    this.vitesse = parcouru / Math.max(dt, 1e-6);
    this.distanceParcourue += parcouru;
    // l'œil suit le sol avec un peu d'inertie (escaliers, bosses)
    const cible = this.pied + HAUTEUR_YEUX;
    this.oeil += (cible - this.oeil) * Math.min(1, dt * 12);
    if (Math.abs(cible - this.oeil) > 3) this.oeil = cible;
    return loc;
  }

  /** Changement d'origine : le monde tourne de -theta et se translate ; le visiteur suit. */
  reraciner(x: number, z: number, y: number, dTheta: number) {
    const dy = y - this.pied;
    this.x = x;
    this.z = z;
    this.pied = y;
    this.oeil += dy;
    this.yaw -= dTheta;
  }
}
