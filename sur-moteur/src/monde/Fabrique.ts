/**
 * Fabrique, sur le fil de rendu, les objets three.js d'un glb décodé par le Worker.
 * Aucune copie : les attributs sont des vues sur le tampon transféré, les matrices
 * d'instances sont déjà calculées, les sphères englobantes aussi (pas de parcours
 * des sommets ni des instances à la première image). Les géométries d'un même
 * mesh sont partagées entre les nœuds qui le référencent (prototypes par tuile).
 */
import * as THREE from 'three';
import type { Materiaux } from '../rendu/Materiaux';
import type { DescriptionGlb, NoeudGlb, PrimitiveGlb } from './glbMosaique';

export class Fabrique {
  private geos = new Map<string, THREE.BufferGeometry>();

  constructor(
    readonly desc: DescriptionGlb,
    readonly fichier: ArrayBuffer,
    private readonly materiaux: Materiaux,
  ) {}

  private geometrie(mi: number, pi: number, p: PrimitiveGlb): THREE.BufferGeometry {
    const cle = `${mi}:${pi}`;
    let g = this.geos.get(cle);
    if (g) return g;
    g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.fichier, p.position.offset, p.position.longueur), 3));
    if (p.couleur) g.setAttribute('color', new THREE.BufferAttribute(new Uint16Array(this.fichier, p.couleur.offset, p.couleur.longueur), 4, true));
    if (p.index) g.setIndex(new THREE.BufferAttribute(p.index.type === 'u32' ? new Uint32Array(this.fichier, p.index.offset, p.index.longueur) : new Uint16Array(this.fichier, p.index.offset, p.index.longueur), 1));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(p.sphere[0], p.sphere[1], p.sphere[2]), p.sphere[3]);
    g.boundingBox = new THREE.Box3(new THREE.Vector3(...p.min), new THREE.Vector3(...p.max));
    this.geos.set(cle, g);
    return g;
  }

  /** Objet du nœud `i` et de ses descendants. */
  objet(i: number): THREE.Object3D {
    const n = this.desc.noeuds[i];
    const o = this.coeur(n);
    o.name = n.nom;
    if (n.translation) o.position.fromArray(n.translation);
    if (n.rotation) o.quaternion.fromArray(n.rotation);
    if (n.echelle) o.scale.fromArray(n.echelle);
    if (n.extras) o.userData = { ...n.extras };
    for (const e of n.enfants) o.add(this.objet(e));
    return o;
  }

  /** Tous les nœuds racines, dans un groupe (lointains). */
  tout(): THREE.Group {
    const g = new THREE.Group();
    for (const r of this.desc.racines) g.add(this.objet(r));
    return g;
  }

  private coeur(n: NoeudGlb): THREE.Object3D {
    if (n.mesh < 0) return new THREE.Group();
    const m = this.desc.meshes[n.mesh];
    const parts: THREE.Mesh[] = [];
    let matrices: THREE.InstancedBufferAttribute | null = null;
    let couleurs: THREE.InstancedBufferAttribute | null = null;
    if (n.instances) {
      matrices = new THREE.InstancedBufferAttribute(n.instances.matrices, 16);
      if (n.instances.couleurs) couleurs = new THREE.InstancedBufferAttribute(n.instances.couleurs, 3);
    }
    m.primitives.forEach((p, pi) => {
      const g = this.geometrie(n.mesh, pi, p);
      let mesh: THREE.Mesh;
      if (n.instances) {
        const im = new THREE.InstancedMesh(g, this.materiaux.get(p.materiau), 0);
        im.instanceMatrix = matrices!;
        im.instanceColor = couleurs;
        im.count = n.instances.nombre;
        const s = n.instances.sphere;
        im.boundingSphere = new THREE.Sphere(new THREE.Vector3(s[0], s[1], s[2]), s[3]);
        mesh = im;
      } else mesh = new THREE.Mesh(g, this.materiaux.get(p.materiau));
      this.materiaux.regler(mesh, p.materiau);
      parts.push(mesh);
    });
    if (parts.length === 1) return parts[0];
    const g = new THREE.Group();
    for (const p of parts) g.add(p);
    return g;
  }
}
