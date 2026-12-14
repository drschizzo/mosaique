/**
 * Mesures de fluidité et de charge : durée de chaque image, longues tâches du
 * fil principal, triangles et appels de dessin, mémoire GPU de géométrie
 * résidente, tas JavaScript. Le bilan isole les fenêtres autour des transitions
 * (préchargement, passations), là où le streaming travaille.
 */
export interface Echantillon {
  /** Temps de simulation (s). */
  t: number;
  dtMs: number;
  triangles: number;
  appels: number;
  gpuOctets: number;
  geometries: number;
  tasOctets: number;
  noeud: string;
}

export interface Moment {
  nom: string;
  temps: number;
  noeud?: string;
}

export interface BilanFenetre {
  nom: string;
  noeud?: string;
  temps: number;
  images: number;
  imageMaxMs: number;
  imagesAuDela50ms: number;
  gpuMoMax: number;
  trianglesMax: number;
}

export interface Bilan {
  images: number;
  duree: number;
  fpsMoyen: number;
  imageMaxMs: number;
  p99Ms: number;
  imagesAuDela50ms: number;
  imagesAuDela33ms: number;
  longuesTachesMs: number[];
  charge: {
    trianglesMax: number;
    trianglesMoyen: number;
    appelsMax: number;
    appelsMoyen: number;
    gpuMoMax: number;
    gpuMoFin: number;
    geometriesMax: number;
    geometriesDebut: number;
    geometriesFin: number;
    tasMoMax: number | null;
  };
  /** Fenêtres de ±`demiFenetre` s autour des moments donnés (passations, préchargements, détails prêts). */
  transitions: BilanFenetre[];
  /** Série échantillonnée (une valeur par demi-seconde) pour tracer la traversée. */
  serie: { t: number; msMax: number; triangles: number; appels: number; gpuMo: number; geometries: number; tasMo: number | null; noeud: string }[];
}

const MO = 2 ** 20;

export class Mesures {
  private echantillons: Echantillon[] = [];
  private longues: number[] = [];
  private enCours = false;
  private obs: PerformanceObserver | null = null;
  fpsAffiche = 0;
  private fenetre: number[] = [];
  dernier: Echantillon | null = null;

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
  }

  echantillon(e: Echantillon) {
    this.dernier = e;
    if (this.enCours) this.echantillons.push(e);
  }

  static tas(): number {
    return (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory?.usedJSHeapSize ?? -1;
  }

  demarrer() {
    this.echantillons = [];
    this.longues = [];
    this.enCours = true;
  }

  arreter(moments: Moment[] = [], demiFenetre = 3): Bilan {
    this.enCours = false;
    const e = this.echantillons.slice(1); // la première image inclut l'attente du démarrage
    const d = e.map((x) => x.dtMs);
    const total = d.reduce((a, b) => a + b, 0);
    const tri = [...d].sort((a, b) => a - b);
    const max = (f: (x: Echantillon) => number, l = e) => l.reduce((m, x) => Math.max(m, f(x)), 0);
    const moy = (f: (x: Echantillon) => number) => (e.length ? e.reduce((s, x) => s + f(x), 0) / e.length : 0);
    const tas = e.filter((x) => x.tasOctets >= 0);
    const transitions = moments.map((m) => {
      const f = e.filter((x) => Math.abs(x.t - m.temps) <= demiFenetre);
      return {
        nom: m.nom,
        noeud: m.noeud,
        temps: m.temps,
        images: f.length,
        imageMaxMs: max((x) => x.dtMs, f),
        imagesAuDela50ms: f.filter((x) => x.dtMs > 50).length,
        gpuMoMax: max((x) => x.gpuOctets, f) / MO,
        trianglesMax: max((x) => x.triangles, f),
      };
    });
    const serie: Bilan['serie'] = [];
    for (const x of e) {
      const k = Math.floor(x.t * 2) / 2;
      const s = serie[serie.length - 1];
      if (!s || s.t !== k) serie.push({ t: k, msMax: x.dtMs, triangles: x.triangles, appels: x.appels, gpuMo: x.gpuOctets / MO, geometries: x.geometries, tasMo: x.tasOctets >= 0 ? x.tasOctets / MO : null, noeud: x.noeud });
      else {
        s.msMax = Math.max(s.msMax, x.dtMs);
        s.triangles = Math.max(s.triangles, x.triangles);
        s.appels = Math.max(s.appels, x.appels);
        s.gpuMo = Math.max(s.gpuMo, x.gpuOctets / MO);
        s.geometries = x.geometries;
      }
    }
    return {
      images: d.length,
      duree: total / 1000,
      fpsMoyen: d.length / (total / 1000),
      imageMaxMs: tri[tri.length - 1] ?? 0,
      p99Ms: tri[Math.floor(tri.length * 0.99)] ?? 0,
      imagesAuDela50ms: d.filter((x) => x > 50).length,
      imagesAuDela33ms: d.filter((x) => x > 33.4).length,
      longuesTachesMs: this.longues,
      charge: {
        trianglesMax: max((x) => x.triangles),
        trianglesMoyen: Math.round(moy((x) => x.triangles)),
        appelsMax: max((x) => x.appels),
        appelsMoyen: Math.round(moy((x) => x.appels)),
        gpuMoMax: max((x) => x.gpuOctets) / MO,
        gpuMoFin: (e[e.length - 1]?.gpuOctets ?? 0) / MO,
        geometriesMax: max((x) => x.geometries),
        geometriesDebut: e[0]?.geometries ?? 0,
        geometriesFin: e[e.length - 1]?.geometries ?? 0,
        tasMoMax: tas.length ? max((x) => x.tasOctets, tas) / MO : null,
      },
      transitions,
      serie,
    };
  }
}
