/**
 * Jeu restreint de matériaux communs, imposé par le moteur 0.1. Le host les
 * crée et compile une fois au démarrage : charger une région pendant la
 * traversée ne compile jamais de shader (source d'à-coups).
 */
import * as THREE from 'three';

export type NomMateriau = 'sol' | 'roche' | 'feuillage' | 'ecorce' | 'eau' | 'pierre' | 'bois' | 'metal' | 'balise' | 'brume';

export class Materiaux {
  readonly table = new Map<string, THREE.Material>();

  constructor() {
    const std = (p: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, metalness: 0, ...p });
    this.table.set('sol', std({ roughness: 0.97 }));
    this.table.set('roche', std({ roughness: 0.92 }));
    this.table.set('feuillage', std({ roughness: 0.85 }));
    this.table.set('ecorce', std({ roughness: 0.95 }));
    this.table.set('pierre', std({ roughness: 0.9 }));
    this.table.set('bois', std({ roughness: 0.88 }));
    this.table.set('metal', std({ roughness: 0.38, metalness: 0.65 }));
    this.table.set('balise', std({ roughness: 0.7, emissive: new THREE.Color('#ff8a2a'), emissiveIntensity: 0 }));
    this.table.set('eau', std({ roughness: 0.12, transparent: true, opacity: 0.72, depthWrite: false }));
    this.table.set('brume', new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.5, depthWrite: false, fog: true }));
    this.halo = new THREE.SpriteMaterial({ map: textureHalo(), color: new THREE.Color('#ffb060'), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, fog: true });
  }

  /** Halo additif des sources lumineuses (feux) : sprite, pas de lumière dynamique (pas de recompilation). */
  readonly halo: THREE.SpriteMaterial;

  get(nom: string): THREE.Material {
    return this.table.get(nom) ?? this.table.get('pierre')!;
  }

  /** Matériau commun et ombres selon la nature du matériau. */
  regler(m: THREE.Mesh, nom: string) {
    m.material = this.get(nom);
    m.userData.materiau = nom;
    const transparent = nom === 'eau' || nom === 'brume';
    m.castShadow = !transparent;
    m.receiveShadow = !transparent;
  }

  /** Remplace les matériaux glTF par les matériaux communs ; ombres selon la nature. */
  adopter(racine: THREE.Object3D) {
    racine.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      const nom = (m.material as THREE.Material).userData?.mosaique?.materiau ?? (m.material as THREE.Material).name;
      (m.material as THREE.Material).dispose();
      m.material = this.get(nom);
      m.userData.materiau = nom;
      const transparent = nom === 'eau' || nom === 'brume';
      m.castShadow = !transparent && nom !== 'sol';
      m.receiveShadow = !transparent;
      if (nom === 'sol') m.castShadow = true;
    });
  }

  /** Scène de préchauffage : chaque matériau sous chacune des variantes de géométrie utilisées. */
  scenePrechauffage(): THREE.Group {
    const g = new THREE.Group();
    const geo = new THREE.BoxGeometry(0.01, 0.01, 0.01).toNonIndexed();
    const n = geo.attributes.position.count;
    geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 4).fill(1), 4));
    let i = 0;
    for (const [nom, mat] of this.table) {
      const simple = new THREE.Mesh(geo, mat);
      const inst = new THREE.InstancedMesh(geo, mat, 1);
      const instC = new THREE.InstancedMesh(geo, mat, 1);
      instC.setColorAt(0, new THREE.Color(1, 1, 1));
      for (const o of [simple, inst, instC]) {
        o.position.set((i++ % 10) * 0.02, 0, 0);
        o.castShadow = nom !== 'eau' && nom !== 'brume';
        o.receiveShadow = true;
        o.frustumCulled = false;
        g.add(o);
      }
    }
    const sp = new THREE.Sprite(this.halo);
    sp.frustumCulled = false;
    g.add(sp);
    return g;
  }
}

function textureHalo(): THREE.Texture {
  const n = 64;
  const c = document.createElement('canvas');
  c.width = c.height = n;
  const x = c.getContext('2d')!;
  const g = x.createRadialGradient(n / 2, n / 2, 0, n / 2, n / 2, n / 2);
  g.addColorStop(0, 'rgba(255,255,255,1)');
  g.addColorStop(0.25, 'rgba(255,255,255,0.45)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g;
  x.fillRect(0, 0, n, n);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
