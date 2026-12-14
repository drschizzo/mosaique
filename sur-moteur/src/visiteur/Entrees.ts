/** Entrées du visiteur : clavier et souris (pointer lock), ou pilote automatique. */
export interface Intention {
  avant: number; // -1..1
  lateral: number; // -1..1 (droite positive)
  courir: boolean;
  dYaw: number;
  dPitch: number;
  utiliser: boolean;
}

export class Clavier {
  private touches = new Set<string>();
  private dx = 0;
  private dy = 0;
  private utiliser = false;
  sensibilite = 0.0022;

  constructor(private readonly cible: HTMLElement) {
    window.addEventListener('keydown', (e) => {
      this.touches.add(e.code);
      if (e.code === 'KeyE' || e.code === 'KeyF') this.utiliser = true;
    });
    window.addEventListener('keyup', (e) => this.touches.delete(e.code));
    window.addEventListener('blur', () => this.touches.clear());
    window.addEventListener('mousemove', (e) => {
      if (document.pointerLockElement !== this.cible) return;
      this.dx += e.movementX;
      this.dy += e.movementY;
    });
  }

  verrouiller() {
    this.cible.requestPointerLock?.();
  }

  get verrouille() {
    return document.pointerLockElement === this.cible;
  }

  lire(): Intention {
    const t = this.touches;
    const avant = (t.has('KeyW') || t.has('KeyZ') || t.has('ArrowUp') ? 1 : 0) - (t.has('KeyS') || t.has('ArrowDown') ? 1 : 0);
    const lateral = (t.has('KeyD') || t.has('ArrowRight') ? 1 : 0) - (t.has('KeyA') || t.has('KeyQ') || t.has('ArrowLeft') ? 1 : 0);
    const i: Intention = { avant, lateral, courir: t.has('ShiftLeft') || t.has('ShiftRight'), dYaw: -this.dx * this.sensibilite, dPitch: -this.dy * this.sensibilite, utiliser: this.utiliser };
    this.dx = this.dy = 0;
    this.utiliser = false;
    return i;
  }
}
