/** Dôme du ciel : dégradé zénith / horizon, halo du soleil, étoiles. Suit la caméra. */
import * as THREE from 'three';
import type { Lumiere } from '../lumiere/ChampLumiere';

export class Ciel {
  readonly mesh: THREE.Mesh;
  private readonly u: Record<string, THREE.IUniform>;

  constructor() {
    this.u = {
      zenith: { value: new THREE.Color() },
      horizon: { value: new THREE.Color() },
      soleilCouleur: { value: new THREE.Color() },
      soleilDir: { value: new THREE.Vector3(0, 1, 0) },
      etoiles: { value: 0 },
      brume: { value: new THREE.Color() },
      densiteBrume: { value: 0 },
    };
    const mat = new THREE.ShaderMaterial({
      uniforms: this.u,
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      vertexShader: /* glsl */ `
        varying vec3 vDir;
        void main() {
          vDir = normalize(position);
          vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          gl_Position = p.xyww;
        }`,
      fragmentShader: /* glsl */ `
        uniform vec3 zenith; uniform vec3 horizon; uniform vec3 soleilCouleur; uniform vec3 soleilDir;
        uniform float etoiles; uniform vec3 brume; uniform float densiteBrume;
        varying vec3 vDir;
        float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
        void main() {
          vec3 d = normalize(vDir);
          float h = clamp(d.y, -0.2, 1.0);
          vec3 c = mix(horizon, zenith, pow(max(h, 0.0), 0.55));
          float s = max(dot(d, soleilDir), 0.0);
          c += soleilCouleur * (pow(s, 900.0) * 6.0 + pow(s, 12.0) * 0.35 + pow(s, 3.0) * 0.12 * (1.0 - h));
          if (etoiles > 0.0 && d.y > 0.0) {
            vec3 q = floor(d * 380.0);
            float e = step(0.9965, hash(q));
            c += vec3(e) * etoiles * smoothstep(0.0, 0.25, d.y);
          }
          // la brume épaisse mange aussi le ciel
          float b = clamp(densiteBrume * 14.0, 0.0, 1.0) * (1.0 - 0.6 * max(h, 0.0));
          c = mix(c, brume, b);
          if (d.y < 0.0) c = mix(c, brume, clamp(-d.y * 6.0, 0.0, 1.0));
          gl_FragColor = vec4(c, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    });
    this.mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16), mat);
    this.mesh.scale.setScalar(4000);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = -1;
  }

  appliquer(l: Lumiere, dirSoleil: THREE.Vector3) {
    (this.u.zenith.value as THREE.Color).setRGB(...l.zenith, THREE.SRGBColorSpace);
    (this.u.horizon.value as THREE.Color).setRGB(...l.horizon, THREE.SRGBColorSpace);
    (this.u.soleilCouleur.value as THREE.Color).setRGB(...l.soleil, THREE.SRGBColorSpace).multiplyScalar(Math.min(1, l.intensiteSoleil / 1.5 + 0.15));
    (this.u.soleilDir.value as THREE.Vector3).copy(dirSoleil);
    this.u.etoiles.value = l.etoiles;
    (this.u.brume.value as THREE.Color).setRGB(...l.brouillard, THREE.SRGBColorSpace);
    this.u.densiteBrume.value = l.densiteBrouillard;
  }
}
