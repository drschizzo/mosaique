/**
 * Interprète des commandes de région. Les animations sont déclaratives : la
 * région les lance une fois, le host les évalue à chaque image sans code d'auteur.
 */
import * as THREE from 'three';
import type { Animation, Commande } from '@mosaique/protocole';

interface AnimActive {
  cible: THREE.Object3D;
  anim: Animation;
  debut: number;
}

interface Base {
  position: THREE.Vector3;
  rotation: THREE.Euler;
  echelle: THREE.Vector3;
}

const douce = (t: number) => t * t * (3 - 2 * t);

export class Instances {
  private parId = new Map<string, THREE.Object3D>();
  private bases = new Map<THREE.Object3D, Base>();
  private anims: AnimActive[] = [];
  private modeles = new Map<string, THREE.Object3D>();
  inconnues = 0;

  constructor(readonly racine: THREE.Object3D, private materiauBalise: THREE.Material, private halo?: THREE.SpriteMaterial) {
    racine.traverse((o) => {
      const id = o.userData?.mosaique?.instance;
      if (id) {
        this.parId.set(id, o);
        this.modeles.set(id, o);
        this.bases.set(o, { position: o.position.clone(), rotation: o.rotation.clone(), echelle: o.scale.clone() });
      }
    });
  }

  ids() {
    return [...this.parId.keys()];
  }

  objet(id: string) {
    return this.parId.get(id);
  }

  appliquer(c: Commande, temps: number) {
    if (c.op === 'creer') {
      const m = this.modeles.get(c.modele);
      if (!m) return void this.inconnues++;
      const o = m.clone(true);
      o.position.set(...c.position);
      if (c.rotation) o.rotation.set(...c.rotation);
      if (c.echelle) o.scale.setScalar(c.echelle);
      (m.parent ?? this.racine).add(o);
      this.parId.set(c.id, o);
      this.bases.set(o, { position: o.position.clone(), rotation: o.rotation.clone(), echelle: o.scale.clone() });
      return;
    }
    const o = this.parId.get(c.op === 'supprimer' ? c.id : c.cible);
    if (!o) return void this.inconnues++;
    if (c.op === 'supprimer') {
      o.removeFromParent();
      this.parId.delete(c.id);
      return;
    }
    if (c.op === 'animer') {
      this.anims = this.anims.filter((a) => !(a.cible === o && a.anim.propriete === c.animation.propriete));
      this.anims.push({ cible: o, anim: c.animation, debut: temps });
      return;
    }
    this.definir(o, c.propriete, c.valeur);
  }

  private definir(o: THREE.Object3D, propriete: string, valeur: unknown) {
    const base = this.bases.get(o)!;
    switch (propriete) {
      case 'visible':
        o.visible = !!valeur;
        break;
      case 'position':
        base.position.fromArray(valeur as number[]);
        o.position.copy(base.position);
        break;
      case 'rotation':
        base.rotation.set(...(valeur as [number, number, number]));
        o.rotation.copy(base.rotation);
        break;
      case 'echelle':
        typeof valeur === 'number' ? base.echelle.setScalar(valeur) : base.echelle.fromArray(valeur as number[]);
        o.scale.copy(base.echelle);
        break;
      case 'emission':
        this.emission(o, Number(valeur));
        break;
    }
  }

  /** L'émission est propre à l'instance : clone du matériau commun (même programme, pas de compilation). */
  private emission(o: THREE.Object3D, v: number) {
    o.traverse((m) => {
      const mesh = m as THREE.Mesh;
      if (!mesh.isMesh || mesh.userData.materiau !== 'balise') return;
      if (mesh.material === this.materiauBalise) mesh.material = this.materiauBalise.clone();
      (mesh.material as THREE.MeshStandardMaterial).emissiveIntensity = v;
      if (!this.halo) return;
      let sp = mesh.userData.halo as THREE.Sprite | undefined;
      if (!sp) {
        mesh.geometry.computeBoundingSphere();
        sp = new THREE.Sprite(this.halo.clone());
        sp.position.copy(mesh.geometry.boundingSphere!.center);
        mesh.add(sp);
        mesh.userData.halo = sp;
      }
      const k = Math.min(1.4, v / 3);
      sp.visible = v > 0.05;
      sp.scale.setScalar(2.6 * (0.6 + 0.4 * k));
      (sp.material as THREE.SpriteMaterial).opacity = Math.min(1, k);
    });
  }

  /** Évalue les animations actives à l'instant `temps` (secondes). */
  mettreAJour(temps: number) {
    const finies: AnimActive[] = [];
    for (const a of this.anims) {
      const t = temps - a.debut - (a.anim.retard ?? 0);
      if (t < 0) continue;
      const base = this.bases.get(a.cible)!;
      if (a.anim.type === 'oscillation') {
        const { amplitude, frequence, amortissement, axe } = a.anim;
        const v = amplitude * Math.exp(-amortissement * t) * Math.sin(2 * Math.PI * frequence * t);
        if (a.anim.propriete === 'rotation') {
          a.cible.rotation.copy(base.rotation);
          a.cible.rotation[(['x', 'y', 'z'] as const)[axe]] += v;
        } else {
          a.cible.position.copy(base.position);
          a.cible.position.setComponent(axe, base.position.getComponent(axe) + v);
        }
        if (amplitude * Math.exp(-amortissement * t) < 1e-3) finies.push(a);
        continue;
      }
      const cles = a.anim.cles;
      const duree = cles[cles.length - 1][0];
      let u = a.anim.boucle && duree > 0 ? t % duree : Math.min(t, duree);
      let i = 0;
      while (i < cles.length - 2 && cles[i + 1][0] <= u) i++;
      const [t0, v0] = cles[i];
      const [t1, v1] = cles[Math.min(i + 1, cles.length - 1)];
      let k = t1 > t0 ? (u - t0) / (t1 - t0) : 1;
      k = Math.min(Math.max(k, 0), 1);
      if (a.anim.interpolation === 'douce') k = douce(k);
      const val = Array.isArray(v0) ? (v0 as number[]).map((x, j) => x + ((v1 as number[])[j] - x) * k) : (v0 as number) + ((v1 as number) - (v0 as number)) * k;
      this.definirAnime(a.cible, a.anim.propriete, val);
      if (!a.anim.boucle && t >= duree) finies.push(a);
    }
    if (finies.length) this.anims = this.anims.filter((a) => !finies.includes(a));
  }

  private definirAnime(o: THREE.Object3D, p: string, v: number | number[]) {
    if (p === 'emission') return this.emission(o, v as number);
    if (p === 'position') o.position.fromArray(v as number[]);
    if (p === 'rotation') o.rotation.set(...(v as [number, number, number]));
    if (p === 'echelle') typeof v === 'number' ? o.scale.setScalar(v) : o.scale.fromArray(v);
  }

  get nbAnimations() {
    return this.anims.length;
  }
}
