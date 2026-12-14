/** Chargement des chunks d'un nœud : sol (collisions), lointain, détail. */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import type { NoeudMonde } from './types';

export class Chargeur {
  private gltf = new GLTFLoader();
  octetsCharges = 0;

  constructor(private readonly base: string) {}

  url(noeud: NoeudMonde, fichier: string): string {
    const f = noeud.fichiers[fichier];
    return `${this.base}noeuds/${noeud.id}/${f.chemin}?v=${f.sha256.slice(0, 12)}`;
  }

  urlAbsolue(noeud: NoeudMonde, fichier: string): string {
    return new URL(this.url(noeud, fichier), location.href).href;
  }

  private async octets(noeud: NoeudMonde, fichier: string): Promise<ArrayBuffer> {
    const r = await fetch(this.url(noeud, fichier));
    if (!r.ok) throw new Error(`${noeud.id}/${fichier} : HTTP ${r.status}`);
    const b = await r.arrayBuffer();
    this.octetsCharges += b.byteLength;
    return b;
  }

  async sol(noeud: NoeudMonde): Promise<Float32Array> {
    return new Float32Array(await this.octets(noeud, noeud.sol.fichier));
  }

  async glbMesure(noeud: NoeudMonde, fichier: string) {
    const t0 = performance.now();
    const b = await this.octets(noeud, fichier);
    const telechargementMs = performance.now() - t0;
    const g = await this.gltf.parseAsync(b, '');
    g.scene.name = `${noeud.id}:${fichier}`;
    return { scene: g.scene, octets: b.byteLength, telechargementMs };
  }

  async glb(noeud: NoeudMonde, fichier: string): Promise<THREE.Group> {
    const b = await this.octets(noeud, fichier);
    const g = await this.gltf.parseAsync(b, '');
    g.scene.name = `${noeud.id}:${fichier}`;
    return g.scene;
  }
}

export function liberer(o: THREE.Object3D) {
  o.traverse((m) => {
    const mesh = m as THREE.Mesh;
    if (mesh.isMesh) mesh.geometry.dispose();
    if ((m as THREE.InstancedMesh).isInstancedMesh) (m as THREE.InstancedMesh).dispose();
  });
  o.removeFromParent();
}
