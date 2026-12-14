/** Le sur-moteur est le seul à dessiner : un renderer, une scène, une caméra. */
import * as THREE from 'three';
import type { Lumiere } from '../lumiere/ChampLumiere';
import { Ciel } from './Ciel';
import { Materiaux } from './Materiaux';

export interface OptionsRendu {
  pixelRatio: number;
  ombres: boolean;
  tailleOmbre: number;
}

export class Rendu {
  readonly renderer: THREE.WebGLRenderer;
  readonly scene = new THREE.Scene();
  readonly camera: THREE.PerspectiveCamera;
  readonly materiaux = new Materiaux();
  readonly monde = new THREE.Group();
  readonly soleil: THREE.DirectionalLight;
  readonly ambiante: THREE.HemisphereLight;
  readonly ciel = new Ciel();
  private readonly cibleChauffe = new THREE.WebGLRenderTarget(4, 4);
  readonly dirSoleil = new THREE.Vector3(0, 1, 0);

  constructor(canvas: HTMLCanvasElement, readonly options: OptionsRendu) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance', stencil: false });
    this.renderer.setPixelRatio(options.pixelRatio);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.shadowMap.enabled = options.ombres;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.camera = new THREE.PerspectiveCamera(70, 1, 0.1, 2500);
    this.camera.rotation.order = 'YXZ';
    this.scene.add(this.monde, this.camera, this.ciel.mesh);
    this.scene.fog = new THREE.FogExp2(0xc8dbea, 0.004);

    this.soleil = new THREE.DirectionalLight(0xffffff, 3);
    this.soleil.castShadow = options.ombres;
    const s = this.soleil.shadow;
    s.mapSize.set(options.tailleOmbre, options.tailleOmbre);
    s.camera.left = -70;
    s.camera.right = 70;
    s.camera.top = 70;
    s.camera.bottom = -70;
    s.camera.near = 1;
    s.camera.far = 400;
    s.bias = -0.0004;
    s.normalBias = 0.05;
    this.scene.add(this.soleil, this.soleil.target);
    this.ambiante = new THREE.HemisphereLight(0xb4d2f2, 0x5e5a48, 0.8);
    this.scene.add(this.ambiante);
    this.redimensionner();
  }

  redimensionner() {
    const c = this.renderer.domElement;
    const w = c.clientWidth || window.innerWidth;
    const h = c.clientHeight || window.innerHeight;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  /** Compile tous les programmes (matériaux × variantes, ombres comprises) avant la première image. */
  prechauffer() {
    const g = this.materiaux.scenePrechauffage();
    g.position.copy(this.camera.position).add(new THREE.Vector3(0, 0, -2).applyQuaternion(this.camera.quaternion));
    this.scene.add(g);
    this.renderer.compile(this.scene, this.camera);
    this.renderer.setRenderTarget(this.cibleChauffe);
    this.renderer.render(this.scene, this.camera);
    this.renderer.setRenderTarget(null);
    this.scene.remove(g);
  }

  /** Envoie la géométrie d'un objet au GPU hors écran, pour qu'il ne coûte rien à sa première apparition. */
  chaufferObjet(o: THREE.Object3D) {
    const visible = o.visible;
    o.visible = true;
    const parent = o.parent;
    const s = new THREE.Scene();
    s.add(o);
    const cam = this.camera.clone();
    this.renderer.setRenderTarget(this.cibleChauffe);
    const auto = this.renderer.shadowMap.autoUpdate;
    this.renderer.shadowMap.autoUpdate = false;
    // une caméra qui regarde l'objet : sans culling, tout est envoyé
    o.traverse((m) => ((m as THREE.Mesh).isMesh ? (m.userData.fc = m.frustumCulled, (m.frustumCulled = false)) : null));
    this.renderer.render(s, cam);
    o.traverse((m) => ((m as THREE.Mesh).isMesh ? (m.frustumCulled = m.userData.fc ?? true) : null));
    this.renderer.shadowMap.autoUpdate = auto;
    this.renderer.setRenderTarget(null);
    s.remove(o);
    if (parent) parent.add(o);
    o.visible = visible;
  }

  /**
   * Téléverse sur le GPU la géométrie et les instances d'objets fraîchement ajoutés, sans rien
   * dessiner (drawRange vide) : le coût est celui du transfert, pas de la rastérisation.
   */
  televerser(objets: THREE.Object3D[]) {
    if (!objets.length) return;
    const s = new THREE.Scene();
    const parents = objets.map((o) => o.parent);
    const geos = new Map<THREE.BufferGeometry, { start: number; count: number }>();
    const etats: [THREE.Object3D, boolean, boolean][] = [];
    for (const o of objets) {
      s.add(o);
      o.traverse((m) => {
        etats.push([m, m.visible, m.frustumCulled]);
        m.visible = true;
        m.frustumCulled = false;
        const g = (m as THREE.Mesh).geometry as THREE.BufferGeometry | undefined;
        if ((m as THREE.Mesh).isMesh && g && !geos.has(g)) {
          geos.set(g, { ...g.drawRange });
          g.setDrawRange(0, 0);
        }
      });
    }
    const auto = this.renderer.shadowMap.autoUpdate;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.setRenderTarget(this.cibleChauffe);
    this.renderer.render(s, this.camera);
    this.renderer.setRenderTarget(null);
    this.renderer.shadowMap.autoUpdate = auto;
    for (const [g, r] of geos) g.setDrawRange(r.start, r.count);
    for (const [m, v, f] of etats) {
      m.visible = v;
      m.frustumCulled = f;
    }
    objets.forEach((o, i) => parents[i]?.add(o));
  }

  appliquerLumiere(l: Lumiere) {
    const ce = Math.cos(l.elevation);
    this.dirSoleil.set(Math.sin(l.azimut) * ce, Math.sin(l.elevation), Math.cos(l.azimut) * ce).normalize();
    this.soleil.color.setRGB(...l.soleil, THREE.SRGBColorSpace);
    this.soleil.intensity = l.elevation > -0.05 ? l.intensiteSoleil * Math.min(1, (l.elevation + 0.05) / 0.12) : 0;
    this.ambiante.color.setRGB(...l.ciel, THREE.SRGBColorSpace);
    this.ambiante.groundColor.setRGB(...l.sol, THREE.SRGBColorSpace);
    this.ambiante.intensity = l.intensiteAmbiante * 1.3;
    const fog = this.scene.fog as THREE.FogExp2;
    fog.color.setRGB(...l.brouillard, THREE.SRGBColorSpace);
    fog.density = l.densiteBrouillard;
    this.renderer.toneMappingExposure = l.exposition;
    this.ciel.appliquer(l, this.dirSoleil);
  }

  /** L'ombre suit le visiteur, calée sur les texels pour éviter le scintillement. */
  suivreOmbre(centre: THREE.Vector3) {
    const pas = (140 / this.options.tailleOmbre) * 2;
    const c = new THREE.Vector3(Math.round(centre.x / pas) * pas, centre.y, Math.round(centre.z / pas) * pas);
    this.soleil.target.position.copy(c);
    this.soleil.position.copy(c).addScaledVector(this.dirSoleil.y > 0.02 ? this.dirSoleil : new THREE.Vector3(0, 1, 0), 200);
    this.ciel.mesh.position.copy(this.camera.position);
  }

  dessiner() {
    this.renderer.render(this.scene, this.camera);
  }
}
