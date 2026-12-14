import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { decoderGlb } from '../src/monde/glbMosaique';

/** Construit un glb minimal au format du build : un triangle, un nœud simple et un nœud instancié. */
function glbDeTest(): ArrayBuffer {
  const morceaux: Uint8Array[] = [];
  let taille = 0;
  const vues: any[] = [];
  const accessors: any[] = [];
  const ajouter = (arr: ArrayBufferView, ctype: number, type: string, count: number, extra: any = {}) => {
    while (taille % 4) {
      morceaux.push(new Uint8Array(1));
      taille++;
    }
    vues.push({ buffer: 0, byteOffset: taille, byteLength: arr.byteLength });
    morceaux.push(new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength));
    taille += arr.byteLength;
    accessors.push({ bufferView: vues.length - 1, componentType: ctype, count, type, ...extra });
    return accessors.length - 1;
  };
  const pos = ajouter(new Float32Array([0, 0, 0, 1, 0, 0, 0, 2, 0]), 5126, 'VEC3', 3, { min: [0, 0, 0], max: [1, 2, 0] });
  const col = ajouter(new Uint16Array([65535, 0, 0, 65535, 0, 65535, 0, 65535, 0, 0, 65535, 65535]), 5123, 'VEC4', 3, { normalized: true });
  const idx = ajouter(new Uint16Array([0, 1, 2]), 5123, 'SCALAR', 3);
  const t = ajouter(new Float32Array([10, 0, 0, 0, 0, 5]), 5126, 'VEC3', 2);
  const s45 = Math.sin(Math.PI / 4);
  const r = ajouter(new Float32Array([0, s45, 0, s45, 0, 0, 0, 1]), 5126, 'VEC4', 2);
  const sc = ajouter(new Float32Array([2, 2, 2, 1, 1, 1]), 5126, 'VEC3', 2);
  const doc = {
    asset: { version: '2.0' },
    scene: 0,
    scenes: [{ nodes: [0, 1] }],
    nodes: [
      { name: 'statique', mesh: 0, extras: { mosaique: { tuile: { cle: [0, 0], centre: [0.5, 0], rayon: 1 } } } },
      { name: 'arbres', mesh: 0, extras: { mosaique: { portee: 45, ombre: false } }, extensions: { EXT_mesh_gpu_instancing: { attributes: { TRANSLATION: t, ROTATION: r, SCALE: sc } } } },
    ],
    meshes: [{ name: 'tri', primitives: [{ attributes: { POSITION: pos, COLOR_0: col }, indices: idx, material: 0, mode: 4 }] }],
    materials: [{ name: 'roche', extras: { mosaique: { materiau: 'roche' } } }],
    accessors,
    bufferViews: vues,
    buffers: [{ byteLength: taille }],
  };
  let json = new TextEncoder().encode(JSON.stringify(doc));
  const pad = (4 - (json.length % 4)) % 4;
  json = new Uint8Array([...json, ...new Array(pad).fill(32)]);
  const binPad = (4 - (taille % 4)) % 4;
  const total = 12 + 8 + json.length + 8 + taille + binPad;
  const out = new Uint8Array(total);
  const dv = new DataView(out.buffer);
  dv.setUint32(0, 0x46546c67, true);
  dv.setUint32(4, 2, true);
  dv.setUint32(8, total, true);
  dv.setUint32(12, json.length, true);
  dv.setUint32(16, 0x4e4f534a, true);
  out.set(json, 20);
  dv.setUint32(20 + json.length, taille + binPad, true);
  dv.setUint32(24 + json.length, 0x004e4942, true);
  let o = 28 + json.length;
  for (const m of morceaux) {
    out.set(m, o);
    o += m.length;
  }
  return out.buffer;
}

describe('décodeur glb Mosaïque', () => {
  const fichier = glbDeTest();
  const d = decoderGlb(fichier);

  it('lit meshes, matériaux, vues et sphères englobantes', () => {
    expect(d.racines).toEqual([0, 1]);
    const p = d.meshes[0].primitives[0];
    expect(p.materiau).toBe('roche');
    expect(Array.from(new Float32Array(fichier, p.position.offset, p.position.longueur))).toEqual([0, 0, 0, 1, 0, 0, 0, 2, 0]);
    expect(Array.from(new Uint16Array(fichier, p.index!.offset, p.index!.longueur))).toEqual([0, 1, 2]);
    expect(p.sphere[3]).toBeCloseTo(Math.hypot(1, 2) / 2, 6);
    expect(d.meshes[0].octets).toBe(3 * 12 + 3 * 8 + 3 * 2);
    expect(d.meshes[0].triangles).toBe(1);
    expect(d.noeuds[0].extras).toEqual({ mosaique: { tuile: { cle: [0, 0], centre: [0.5, 0], rayon: 1 } } });
  });

  it('compose les matrices d’instances comme three.js', () => {
    const inst = d.noeuds[1].instances!;
    expect(inst.nombre).toBe(2);
    const s45 = Math.sin(Math.PI / 4);
    const attendu = new THREE.Matrix4().compose(new THREE.Vector3(10, 0, 0), new THREE.Quaternion(0, s45, 0, s45), new THREE.Vector3(2, 2, 2));
    Array.from(inst.matrices.slice(0, 16)).forEach((v, i) => expect(v).toBeCloseTo(attendu.elements[i], 5));
    const attendu2 = new THREE.Matrix4().makeTranslation(0, 0, 5);
    Array.from(inst.matrices.slice(16, 32)).forEach((v, i) => expect(v).toBeCloseTo(attendu2.elements[i], 6));
    // la sphère contient chaque instance du triangle
    const [cx, cy, cz, r] = inst.sphere;
    for (let k = 0; k < 2; k++) {
      const m = new THREE.Matrix4().fromArray(inst.matrices, k * 16);
      for (const p of [[0, 0, 0], [1, 0, 0], [0, 2, 0]]) {
        const v = new THREE.Vector3(...(p as [number, number, number])).applyMatrix4(m);
        expect(Math.hypot(v.x - cx, v.y - cy, v.z - cz)).toBeLessThanOrEqual(r + 1e-6);
      }
    }
  });
});
