/**
 * Chargement des chunks d'un nœud : sol (collisions), lointain, détail.
 * Les glb sont téléchargés et décodés dans un Worker (décodeur Mosaïque) ;
 * le fil de rendu ne reçoit que des tampons transférés et une description.
 */
import * as THREE from 'three';
import type { DescriptionGlb } from './glbMosaique';
import type { NoeudMonde } from './types';

export interface GlbDecode {
  desc: DescriptionGlb;
  fichier: ArrayBuffer;
  octets: number;
  telechargementMs: number;
  decodageMs: number;
}

export class Chargeur {
  octetsCharges = 0;
  private workers: Worker[] = [];
  private attente = new Map<number, { ok: (r: GlbDecode) => void; ko: (e: Error) => void }>();
  private prochain = 0;

  constructor(private readonly base: string, nbWorkers = 2) {
    for (let i = 0; i < nbWorkers; i++) {
      const w = new Worker(new URL('./decodeur.worker.ts', import.meta.url), { type: 'module', name: `decodeur-glb-${i}` });
      w.addEventListener('message', (e: MessageEvent) => {
        const d = e.data;
        const p = this.attente.get(d.id);
        if (!p) return;
        this.attente.delete(d.id);
        if (d.erreur) p.ko(new Error(d.erreur));
        else {
          this.octetsCharges += d.octets;
          p.ok(d as GlbDecode);
        }
      });
      this.workers.push(w);
    }
  }

  url(noeud: NoeudMonde, fichier: string): string {
    const f = noeud.fichiers[fichier];
    return `${this.base}noeuds/${noeud.id}/${f.chemin}?v=${f.sha256.slice(0, 12)}`;
  }

  urlAbsolue(noeud: NoeudMonde, fichier: string): string {
    return new URL(this.url(noeud, fichier), location.href).href;
  }

  async sol(noeud: NoeudMonde): Promise<Float32Array> {
    const r = await fetch(this.url(noeud, noeud.sol.fichier));
    if (!r.ok) throw new Error(`${noeud.id}/${noeud.sol.fichier} : HTTP ${r.status}`);
    const b = await r.arrayBuffer();
    this.octetsCharges += b.byteLength;
    return new Float32Array(b);
  }

  /** Télécharge et décode un glb hors du fil de rendu. */
  glb(noeud: NoeudMonde, fichier: string): Promise<GlbDecode> {
    const id = this.prochain++;
    const w = this.workers[id % this.workers.length];
    return new Promise((ok, ko) => {
      this.attente.set(id, { ok, ko });
      w.postMessage({ id, url: this.urlAbsolue(noeud, fichier) });
    });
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
