/**
 * Détail d'un nœud, livré en tuiles (statique découpé, instances par tuile).
 *
 * - Ajout étalé : les morceaux entrent dans la scène et sont téléversés sur le
 *   GPU quelques-uns par image, sous un budget d'octets et de millisecondes, au
 *   lieu d'un seul bloc qui ferait sauter une image.
 * - Portée : un morceau qui déclare une portée (herbe, fleurs, fougères…) n'est
 *   dessiné que si le visiteur est assez près de sa tuile.
 * - Comptabilité : octets GPU de chaque morceau (géométrie partagée comptée une fois).
 */
import * as THREE from 'three';

export interface InfoTuile {
  cle: [number, number];
  centre: [number, number];
  rayon: number;
}

interface Morceau {
  objet: THREE.Object3D;
  octets: number;
  tuile?: InfoTuile;
  portee?: number;
  ajoute: boolean;
}

export function octetsAttribut(a: THREE.BufferAttribute | THREE.InterleavedBufferAttribute | null | undefined): number {
  if (!a) return 0;
  const arr = (a as THREE.BufferAttribute).array ?? (a as THREE.InterleavedBufferAttribute).data?.array;
  return arr ? arr.byteLength : 0;
}

export function octetsGeometrie(g: THREE.BufferGeometry): number {
  let n = octetsAttribut(g.index);
  for (const nom in g.attributes) n += octetsAttribut(g.attributes[nom] as THREE.BufferAttribute);
  return n;
}

export class Detail {
  readonly morceaux: Morceau[] = [];
  readonly octets: number;
  readonly triangles: number;
  private suivant = 0;
  private tmp = new THREE.Vector3();
  private inverse = new THREE.Matrix4();
  morceauxVisibles = 0;

  constructor(readonly racine: THREE.Object3D) {
    const vues = new Set<THREE.BufferGeometry>();
    let total = 0;
    let tri = 0;
    for (const enfant of [...racine.children]) {
      let octets = 0;
      enfant.traverse((o) => {
        const m = o as THREE.Mesh;
        if (!m.isMesh) return;
        if (!vues.has(m.geometry)) {
          vues.add(m.geometry);
          octets += octetsGeometrie(m.geometry);
        }
        const im = o as THREE.InstancedMesh;
        const n = im.isInstancedMesh ? im.count : 1;
        tri += ((m.geometry.index?.count ?? m.geometry.attributes.position.count) / 3) * n;
        if (im.isInstancedMesh) octets += octetsAttribut(im.instanceMatrix) + octetsAttribut(im.instanceColor);
      });
      const ud = enfant.userData?.mosaique ?? {};
      if (ud.ombre === false) enfant.traverse((o) => ((o as THREE.Mesh).isMesh ? ((o as THREE.Mesh).castShadow = false) : null));
      total += octets;
      this.morceaux.push({ objet: enfant, octets, tuile: ud.tuile, portee: ud.portee ?? undefined, ajoute: false });
      enfant.removeFromParent();
    }
    this.octets = total;
    this.triangles = tri;
  }

  get complet(): boolean {
    return this.suivant >= this.morceaux.length;
  }

  get progression(): number {
    return this.morceaux.length ? this.suivant / this.morceaux.length : 1;
  }

  /**
   * Ordonne les morceaux restants : d'abord ceux sans tuile (instances d'auteur),
   * puis les tuiles les plus proches de `pres` (repère du nœud), les plus grandes portées d'abord.
   */
  ordonner(pres: [number, number] | null) {
    const restants = this.morceaux.slice(this.suivant);
    const cle = (m: Morceau) => {
      if (!m.tuile) return -1e9;
      const d = pres ? Math.hypot(m.tuile.centre[0] - pres[0], m.tuile.centre[1] - pres[1]) : 0;
      return d + (m.portee !== undefined ? 0.5 : 0);
    };
    restants.sort((a, b) => cle(a) - cle(b));
    this.morceaux.splice(this.suivant, restants.length, ...restants);
  }

  /** Ajoute des morceaux jusqu'à épuisement du budget ; renvoie les objets ajoutés (à téléverser). */
  ajouterSuivants(budgetOctets: number, budgetMs: number): { objets: THREE.Object3D[]; octets: number } {
    const t0 = performance.now();
    const objets: THREE.Object3D[] = [];
    let octets = 0;
    while (this.suivant < this.morceaux.length) {
      const m = this.morceaux[this.suivant];
      if (objets.length > 0 && (octets + m.octets > budgetOctets || performance.now() - t0 > budgetMs)) break;
      this.racine.add(m.objet);
      m.ajoute = true;
      objets.push(m.objet);
      octets += m.octets;
      this.suivant++;
    }
    return { objets, octets };
  }

  /** Portée : cache les morceaux trop loin de la caméra (position dans le repère monde). */
  appliquerPortee(camera: THREE.Vector3) {
    this.inverse.copy(this.racine.matrixWorld).invert();
    const p = this.tmp.copy(camera).applyMatrix4(this.inverse);
    let n = 0;
    for (const m of this.morceaux) {
      if (!m.ajoute) continue;
      if (m.portee !== undefined && m.tuile) {
        const d = Math.hypot(p.x - m.tuile.centre[0], p.z - m.tuile.centre[1]) - m.tuile.rayon;
        m.objet.visible = d <= m.portee;
      }
      if (m.objet.visible) n++;
    }
    this.morceauxVisibles = n;
  }
}
