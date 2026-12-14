/**
 * Décodeur des glb produits par le build Mosaïque (sous-ensemble connu de glTF 2.0) :
 * POSITION f32, COLOR_0 u16 normalisé, indices u16/u32, matériau commun nommé dans
 * les extras, EXT_mesh_gpu_instancing (TRANSLATION, ROTATION, SCALE, _COLOR_0).
 *
 * Fonction pure, sans three.js : elle tourne dans un Worker. Les attributs restent
 * des vues sur le tampon binaire (transféré sans copie) ; seules les matrices
 * d'instances sont calculées, une fois pour toutes, hors du fil de rendu.
 */

export interface Vue {
  /** Décalage en octets dans le tampon binaire. */
  offset: number;
  /** Nombre d'éléments (pas d'octets). */
  longueur: number;
}

export interface PrimitiveGlb {
  position: Vue;
  couleur: Vue | null;
  index: (Vue & { type: 'u16' | 'u32' }) | null;
  materiau: string;
  /** Sphère englobante (centre, rayon) tirée des min/max du POSITION. */
  sphere: [number, number, number, number];
  min: [number, number, number];
  max: [number, number, number];
}

export interface MeshGlb {
  nom: string;
  primitives: PrimitiveGlb[];
  /** Octets GPU (sommets + indices), comptés une fois même si plusieurs nœuds partagent le mesh. */
  octets: number;
  triangles: number;
}

export interface InstancesGlb {
  nombre: number;
  /** Matrices 4×4 colonne par colonne (convention three.js), nombre × 16. */
  matrices: Float32Array;
  couleurs: Float32Array | null;
  sphere: [number, number, number, number];
}

export interface NoeudGlb {
  nom: string;
  mesh: number;
  translation?: [number, number, number];
  rotation?: [number, number, number, number];
  echelle?: [number, number, number];
  extras?: Record<string, unknown>;
  enfants: number[];
  instances?: InstancesGlb;
}

export interface DescriptionGlb {
  meshes: MeshGlb[];
  noeuds: NoeudGlb[];
  racines: number[];
}

const F32 = 5126;
const U16 = 5123;
const U32 = 5125;

interface Accessor {
  bufferView: number;
  byteOffset?: number;
  componentType: number;
  count: number;
  type: string;
  min?: number[];
  max?: number[];
}

/** Sépare le JSON et le tampon binaire d'un glb. */
export function lireGlb(fichier: ArrayBuffer): { doc: any; bin: ArrayBuffer; offsetBin: number } {
  const dv = new DataView(fichier);
  if (dv.getUint32(0, true) !== 0x46546c67) throw new Error('pas un glb');
  const lj = dv.getUint32(12, true);
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(fichier, 20, lj)));
  const offsetBin = 20 + lj + 8;
  return { doc, bin: fichier, offsetBin };
}

export function decoderGlb(fichier: ArrayBuffer): DescriptionGlb {
  const { doc, offsetBin } = lireGlb(fichier);
  const vues = doc.bufferViews as { byteOffset?: number; byteLength: number }[];
  const acc = doc.accessors as Accessor[];
  const debut = (a: Accessor) => offsetBin + (vues[a.bufferView].byteOffset ?? 0) + (a.byteOffset ?? 0);
  const taille: Record<string, number> = { SCALAR: 1, VEC3: 3, VEC4: 4 };
  const vue = (i: number): Vue => ({ offset: debut(acc[i]), longueur: acc[i].count * taille[acc[i].type] });
  const f32 = (i: number) => new Float32Array(fichier, debut(acc[i]), acc[i].count * taille[acc[i].type]);
  const materiaux = (doc.materials ?? []).map((m: any) => m.extras?.mosaique?.materiau ?? m.name ?? 'pierre');

  const meshes: MeshGlb[] = (doc.meshes ?? []).map((m: any) => {
    let octets = 0;
    let triangles = 0;
    const primitives = m.primitives.map((p: any): PrimitiveGlb => {
      const pa = acc[p.attributes.POSITION];
      const min = (pa.min ?? [0, 0, 0]) as [number, number, number];
      const max = (pa.max ?? [0, 0, 0]) as [number, number, number];
      const c: [number, number, number] = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2];
      const r = Math.hypot(max[0] - min[0], max[1] - min[1], max[2] - min[2]) / 2;
      const index = p.indices !== undefined ? { ...vue(p.indices), type: (acc[p.indices].componentType === U32 ? 'u32' : 'u16') as 'u16' | 'u32' } : null;
      const couleur = p.attributes.COLOR_0 !== undefined ? vue(p.attributes.COLOR_0) : null;
      if (pa.componentType !== F32 || (couleur && acc[p.attributes.COLOR_0].componentType !== U16)) throw new Error(`mesh ${m.name} : format de sommets inattendu`);
      octets += pa.count * 12 + (couleur ? couleur.longueur * 2 : 0) + (index ? index.longueur * (index.type === 'u32' ? 4 : 2) : 0);
      triangles += (index ? index.longueur : pa.count) / 3;
      return { position: vue(p.attributes.POSITION), couleur, index, materiau: materiaux[p.material] ?? 'pierre', sphere: [c[0], c[1], c[2], r], min, max };
    });
    return { nom: m.name, primitives, octets, triangles };
  });

  const noeuds: NoeudGlb[] = (doc.nodes ?? []).map((n: any): NoeudGlb => {
    const res: NoeudGlb = { nom: n.name, mesh: n.mesh ?? -1, enfants: n.children ?? [] };
    if (n.translation) res.translation = n.translation;
    if (n.rotation) res.rotation = n.rotation;
    if (n.scale) res.echelle = n.scale;
    if (n.extras) res.extras = n.extras;
    const inst = n.extensions?.EXT_mesh_gpu_instancing?.attributes;
    if (inst) res.instances = composerInstances(f32(inst.TRANSLATION), f32(inst.ROTATION), f32(inst.SCALE), inst._COLOR_0 !== undefined ? f32(inst._COLOR_0) : null, meshes[res.mesh]);
    return res;
  });
  return { meshes, noeuds, racines: doc.scenes?.[doc.scene ?? 0]?.nodes ?? [] };
}

/** Matrices TRS (colonne par colonne) et sphère englobante de l'ensemble des instances. */
export function composerInstances(t: Float32Array, q: Float32Array, s: Float32Array, couleurs: Float32Array | null, mesh: MeshGlb | undefined): InstancesGlb {
  const n = t.length / 3;
  const m = new Float32Array(n * 16);
  let lo = [Infinity, Infinity, Infinity];
  let hi = [-Infinity, -Infinity, -Infinity];
  let echMax = 0;
  for (let i = 0; i < n; i++) {
    const x = q[i * 4];
    const y = q[i * 4 + 1];
    const z = q[i * 4 + 2];
    const w = q[i * 4 + 3];
    const sx = s[i * 3];
    const sy = s[i * 3 + 1];
    const sz = s[i * 3 + 2];
    const x2 = x + x;
    const y2 = y + y;
    const z2 = z + z;
    const xx = x * x2;
    const xy = x * y2;
    const xz = x * z2;
    const yy = y * y2;
    const yz = y * z2;
    const zz = z * z2;
    const wx = w * x2;
    const wy = w * y2;
    const wz = w * z2;
    const o = i * 16;
    m[o] = (1 - (yy + zz)) * sx;
    m[o + 1] = (xy + wz) * sx;
    m[o + 2] = (xz - wy) * sx;
    m[o + 4] = (xy - wz) * sy;
    m[o + 5] = (1 - (xx + zz)) * sy;
    m[o + 6] = (yz + wx) * sy;
    m[o + 8] = (xz + wy) * sz;
    m[o + 9] = (yz - wx) * sz;
    m[o + 10] = (1 - (xx + yy)) * sz;
    m[o + 12] = t[i * 3];
    m[o + 13] = t[i * 3 + 1];
    m[o + 14] = t[i * 3 + 2];
    m[o + 15] = 1;
    for (let k = 0; k < 3; k++) {
      lo[k] = Math.min(lo[k], t[i * 3 + k]);
      hi[k] = Math.max(hi[k], t[i * 3 + k]);
    }
    echMax = Math.max(echMax, Math.abs(sx), Math.abs(sy), Math.abs(sz));
  }
  if (!n) {
    lo = [0, 0, 0];
    hi = [0, 0, 0];
  }
  // rayon du mesh autour de son origine (les instances le posent par son origine)
  let rMesh = 0;
  for (const p of mesh?.primitives ?? []) rMesh = Math.max(rMesh, Math.hypot(p.sphere[0], p.sphere[1], p.sphere[2]) + p.sphere[3]);
  const c: [number, number, number] = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
  const r = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 + rMesh * echMax;
  return { nombre: n, matrices: m, couleurs: couleurs ? new Float32Array(couleurs) : null, sphere: [c[0], c[1], c[2], r] };
}

/** Tampons à transférer avec la description (le fichier et les matrices calculées). */
export function transferables(desc: DescriptionGlb, fichier: ArrayBuffer): ArrayBuffer[] {
  const t: ArrayBuffer[] = [fichier];
  for (const n of desc.noeuds) {
    if (n.instances) {
      t.push(n.instances.matrices.buffer as ArrayBuffer);
      if (n.instances.couleurs) t.push(n.instances.couleurs.buffer as ArrayBuffer);
    }
  }
  return t;
}
