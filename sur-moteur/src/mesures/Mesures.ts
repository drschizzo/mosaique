/** Mesures de fluidité : durées d'image, longues tâches du fil principal. */
export interface Bilan {
  images: number;
  duree: number;
  fpsMoyen: number;
  imageMaxMs: number;
  p99Ms: number;
  imagesAuDela50ms: number;
  imagesAuDela33ms: number;
  longuesTachesMs: number[];
}

export class Mesures {
  private durees: number[] = [];
  private longues: number[] = [];
  private enCours = false;
  private obs: PerformanceObserver | null = null;
  fpsAffiche = 0;
  private fenetre: number[] = [];

  constructor() {
    try {
      this.obs = new PerformanceObserver((l) => {
        if (!this.enCours) return;
        for (const e of l.getEntries()) this.longues.push(Math.round(e.duration));
      });
      this.obs.observe({ type: 'longtask', buffered: false });
    } catch {
      this.obs = null;
    }
  }

  image(dtMs: number) {
    this.fenetre.push(dtMs);
    if (this.fenetre.length > 60) this.fenetre.shift();
    this.fpsAffiche = 1000 / (this.fenetre.reduce((a, b) => a + b, 0) / this.fenetre.length);
    if (this.enCours) this.durees.push(dtMs);
  }

  demarrer() {
    this.durees = [];
    this.longues = [];
    this.enCours = true;
  }

  arreter(): Bilan {
    this.enCours = false;
    const d = this.durees.slice(1); // la première image inclut l'attente du démarrage
    const total = d.reduce((a, b) => a + b, 0);
    const tri = [...d].sort((a, b) => a - b);
    return {
      images: d.length,
      duree: total / 1000,
      fpsMoyen: d.length / (total / 1000),
      imageMaxMs: tri[tri.length - 1] ?? 0,
      p99Ms: tri[Math.floor(tri.length * 0.99)] ?? 0,
      imagesAuDela50ms: d.filter((x) => x > 50).length,
      imagesAuDela33ms: d.filter((x) => x > 33.4).length,
      longuesTachesMs: this.longues,
    };
  }
}
