/**
 * Pilote automatique : produit les mêmes intentions que le clavier, donc
 * marche avec la vraie physique. Sert à la traversée scriptée (tests), au banc
 * de mesure et à la capture vidéo.
 */
import type { Hote, Pilote } from '../hote/Hote';
import { appliquer } from '../monde/Graphe';
import type { Vec3 } from '../monde/types';
import type { Intention } from './Entrees';

export type Etape =
  | { suivre: { noeud: string; chemin: string; sens?: 1 | -1; jusqua?: number; depuis?: 'proche' | 'debut' } }
  | { aller: { noeud: string; point: Vec3; tolerance?: number } }
  | { regarder: { noeud: string; point: Vec3 } }
  | { utiliser: true }
  | { attendre: number }
  | { marque: string };

export interface ResultatPilote {
  fini: boolean;
  marques: { nom: string; temps: number; noeud: string }[];
  bloque: boolean;
  etape: number;
}

const RIEN: Intention = { avant: 0, lateral: 0, courir: false, dYaw: 0, dPitch: 0, utiliser: false };

function angleVers(dx: number, dz: number) {
  return Math.atan2(-dx, -dz); // yaw tel que la vue regarde (dx, dz)
}

function ecartAngle(a: number, b: number) {
  let d = (b - a) % (2 * Math.PI);
  if (d > Math.PI) d -= 2 * Math.PI;
  if (d < -Math.PI) d += 2 * Math.PI;
  return d;
}

export class PiloteScript implements Pilote {
  private i = 0;
  private t = 0;
  private cible: Vec3[] | null = null;
  private idx = 0;
  private immobile = 0;
  readonly resultat: ResultatPilote = { fini: false, marques: [], bloque: false, etape: 0 };
  surFin: ((r: ResultatPilote) => void) | null = null;

  constructor(private readonly etapes: Etape[], private readonly courir = true) {}

  private versRacine(h: Hote, noeud: string, p: Vec3): Vec3 | null {
    const pl = h.placements.get(noeud);
    return pl ? appliquer(pl.placement, p) : null;
  }

  private tourner(h: Hote, cibleYaw: number, dt: number): number {
    const d = ecartAngle(h.visiteur.yaw, cibleYaw);
    const max = 3.2 * dt;
    return Math.max(-max, Math.min(max, d));
  }

  private suivant() {
    this.i++;
    this.t = 0;
    this.cible = null;
    this.idx = 0;
    this.immobile = 0;
    this.resultat.etape = this.i;
  }

  intention(h: Hote, dt: number): Intention | null {
    if (this.i >= this.etapes.length) {
      if (!this.resultat.fini) {
        this.resultat.fini = true;
        this.surFin?.(this.resultat);
      }
      return RIEN;
    }
    const e = this.etapes[this.i];
    this.t += dt;
    if ('marque' in e) {
      this.resultat.marques.push({ nom: e.marque, temps: h.temps, noeud: h.courant });
      this.suivant();
      return RIEN;
    }
    if ('attendre' in e) {
      if (this.t >= e.attendre) this.suivant();
      return { ...RIEN, dPitch: -h.visiteur.pitch * Math.min(1, dt * 2) };
    }
    if ('utiliser' in e) {
      const ok = !!h.interactifProche;
      this.suivant();
      return { ...RIEN, utiliser: ok };
    }
    if ('regarder' in e) {
      const p = this.versRacine(h, e.regarder.noeud, e.regarder.point);
      if (!p) return RIEN;
      const yaw = angleVers(p[0] - h.visiteur.x, p[2] - h.visiteur.z);
      const d = this.tourner(h, yaw, dt);
      const pitch = Math.atan2(p[1] - h.visiteur.oeil, Math.hypot(p[0] - h.visiteur.x, p[2] - h.visiteur.z));
      if (Math.abs(d) < 0.02 && this.t > 0.4) this.suivant();
      return { ...RIEN, dYaw: d, dPitch: (pitch - h.visiteur.pitch) * Math.min(1, dt * 4) };
    }
    // déplacement le long d'une liste de points (repère du nœud)
    if (!this.cible) {
      if ('aller' in e) this.cible = [e.aller.point];
      else {
        const pts = h.graphe.noeud(e.suivre.noeud).chemins[e.suivre.chemin];
        if (!pts) throw new Error(`chemin inconnu : ${e.suivre.noeud}/${e.suivre.chemin}`);
        let l = e.suivre.sens === -1 ? [...pts].reverse() : [...pts];
        if (e.suivre.jusqua !== undefined) l = l.slice(0, Math.max(2, Math.round(l.length * e.suivre.jusqua)));
        this.cible = l;
        if (e.suivre.depuis !== 'debut') {
          const ici = h.positionDans(e.suivre.noeud);
          if (ici) {
            let best = 0;
            let dmin = Infinity;
            l.forEach((p, k) => {
              const d = Math.hypot(p[0] - ici[0], p[2] - ici[2]);
              if (d < dmin) {
                dmin = d;
                best = k;
              }
            });
            this.idx = best;
          }
        }
      }
    }
    const noeud = 'aller' in e ? e.aller.noeud : e.suivre.noeud;
    const tol = 'aller' in e ? (e.aller.tolerance ?? 0.8) : 1.2;
    // viser un point un peu en avant sur la ligne (lissage)
    let p = this.versRacine(h, noeud, this.cible[this.idx]);
    while (p && this.idx < this.cible.length - 1 && Math.hypot(p[0] - h.visiteur.x, p[2] - h.visiteur.z) < 2.5) {
      this.idx++;
      p = this.versRacine(h, noeud, this.cible[this.idx]);
    }
    if (!p) return RIEN;
    const dx = p[0] - h.visiteur.x;
    const dz = p[2] - h.visiteur.z;
    const dist = Math.hypot(dx, dz);
    if (this.idx >= this.cible.length - 1 && dist < tol) {
      this.suivant();
      return RIEN;
    }
    const ecart = ecartAngle(h.visiteur.yaw, angleVers(dx, dz));
    const d = this.tourner(h, angleVers(dx, dz), dt);
    if (h.visiteur.vitesse < 0.2 && this.t > 1) this.immobile += dt;
    else this.immobile = 0;
    if (this.immobile > 4) {
      this.resultat.bloque = true;
      console.warn(`pilote bloqué à l'étape ${this.i}`, e);
      this.suivant();
    }
    const lent = dist < 3 && this.idx >= this.cible.length - 1;
    // virage serré : on ralentit et on tourne d'abord (sinon on orbite autour d'une cible trop proche)
    const virage = Math.abs(ecart);
    return { avant: virage > 1.0 ? 0 : virage > 0.5 ? 0.35 : 1, lateral: 0, courir: this.courir && !lent && virage < 0.5, dYaw: d, dPitch: -h.visiteur.pitch * Math.min(1, dt * 2), utiliser: false };
  }
}

/** Scénario du prototype 1 : A (cloche) → marche → B (balises) → marche → A. */
export function scenarioTraversee(h: Hote): Etape[] {
  const a = h.monde.depart.region;
  const liaison = h.graphe.voisins.get(a)!.find((v) => h.graphe.noeud(v.noeud).type === 'marche');
  if (!liaison) throw new Error('aucune marche depuis la région de départ');
  const marche = liaison.noeud;
  const b = h.graphe.voisins.get(marche)!.find((v) => v.noeud !== a)!.noeud;
  const defA = h.graphe.noeud(a);
  const defB = h.graphe.noeud(b);
  const cheminA = Object.keys(defA.chemins).find((c) => {
    const pts = defA.chemins[c];
    const fin = pts[pts.length - 1];
    const port = defA.ports[liaison.portIci].pos;
    return Math.hypot(fin[0] - port[0], fin[2] - port[2]) < 2;
  })!;
  const cloche = defA.interactifs[0];
  const cheminB = Object.keys(defB.chemins)[0];
  // la balise la plus proche de l'endroit où l'on s'arrête dans B
  const ptsB = defB.chemins[cheminB];
  const arret = ptsB[Math.max(1, Math.round(ptsB.length * 0.55)) - 1];
  const balise = defB.instances
    .filter((i) => i.id.startsWith('Balises/'))
    .sort((p, q) => Math.hypot(p.position[0] - arret[0], p.position[2] - arret[2]) - Math.hypot(q.position[0] - arret[0], q.position[2] - arret[2]))[0];
  const sensMarche = liaison.portLa === 'a' ? 1 : -1;
  const etapes: Etape[] = [{ marque: 'depart' }];
  if (cloche) {
    // s'approcher de la cloche, la regarder, la sonner
    const fx = cloche.position[0] - 2.2;
    const fz = cloche.position[2] + 1.0;
    etapes.push({ aller: { noeud: a, point: [fx, 0, fz], tolerance: 0.6 } }, { regarder: { noeud: a, point: cloche.position } }, { utiliser: true }, { marque: 'cloche' }, { attendre: 1.5 });
  }
  etapes.push(
    { suivre: { noeud: a, chemin: cheminA } },
    { marque: 'seuil-a' },
    { suivre: { noeud: marche, chemin: 'Axe', sens: sensMarche, depuis: 'debut' } },
    { marque: 'seuil-b' },
    { suivre: { noeud: b, chemin: cheminB, jusqua: 0.55, depuis: 'debut' } },
  );
  if (balise) etapes.push({ regarder: { noeud: b, point: [balise.position[0], balise.position[1] + 1.5, balise.position[2]] } }, { marque: 'balises' }, { attendre: 2.5 });
  etapes.push(
    { suivre: { noeud: b, chemin: cheminB, sens: -1 } },
    { marque: 'retour-seuil-b' },
    { suivre: { noeud: marche, chemin: 'Axe', sens: (-sensMarche) as 1 | -1, depuis: 'debut' } },
    { marque: 'retour-seuil-a' },
    { suivre: { noeud: a, chemin: cheminA, sens: -1, jusqua: 0.6, depuis: 'debut' } },
    { marque: 'arrivee' },
    // on reste un moment en A : le détail de B, devenu inutile, doit être libéré (contrôle de fuite)
    { attendre: h.options.delaiDechargement + 2 },
    { marque: 'fin' },
  );
  return etapes;
}

/** Scénario terra incognita : on suit le seuil libre jusqu'à ce que le chemin s'efface. */
export function scenarioTerra(h: Hote): Etape[] {
  const a = h.monde.depart.region;
  const lien = h.graphe.voisins.get(a)!.find((v) => h.graphe.noeud(v.noeud).type === 'terra');
  if (!lien) throw new Error('aucun seuil libre depuis la région de départ');
  const defA = h.graphe.noeud(a);
  const port = defA.ports[lien.portIci].pos;
  const chemin = Object.keys(defA.chemins).find((c) => {
    const f = defA.chemins[c][defA.chemins[c].length - 1];
    return Math.hypot(f[0] - port[0], f[2] - port[2]) < 2;
  })!;
  return [{ marque: 'depart' }, { suivre: { noeud: a, chemin } }, { marque: 'seuil-libre' }, { suivre: { noeud: lien.noeud, chemin: 'Axe', depuis: 'debut' } }, { marque: 'brume' }, { attendre: 2 }];
}

/** ?pilote=traversee|terra [&bench] : lance le scénario et publie le résultat dans window.mosaique.resultat. */
export function installerPilote(h: Hote, params: URLSearchParams) {
  const mode = params.get('pilote');
  if (!mode) return;
  const vitesse = Number(params.get('vitesse') ?? 1);
  h.visiteur.multiplicateur = vitesse;
  const p = new PiloteScript(mode === 'terra' ? scenarioTerra(h) : scenarioTraversee(h), params.get('courir') !== '0');
  h.pilote = p;
  h.mesures.demarrer();
  p.surFin = async (r) => {
    const moments = h.evenements
      .filter((e) => ['passation', 'worker-demarre', 'detail-pret', 'detail-libere'].includes(e.type) && e.temps > 0.5)
      .map((e) => ({ nom: e.type, temps: e.temps, noeud: e.noeud }));
    const bilan = h.mesures.arreter(moments);
    const empreintes = await h.terminer();
    const gl = h.rendu.renderer.getContext() as WebGL2RenderingContext;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const res = {
      pilote: r,
      bilan,
      evenements: h.evenements,
      controles: h.controles,
      chargements: h.chargements,
      empreintes,
      journaux: Object.fromEntries(h.journaux),
      etatsSauves: Object.fromEntries(h.etatsSauves),
      ecritures: Object.fromEntries(h.etatMonde),
      bus: h.bus.journal,
      octets: h.chargeur.octetsCharges,
      memoireFin: h.memoireGpu(),
      chargesNoeuds: Object.fromEntries(Object.values(h.monde.noeuds).map((n) => [n.id, { triangles: n.triangles, charge: n.charge }])),
      gpu: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
      ecran: { largeur: innerWidth, hauteur: innerHeight, pixelRatio: h.rendu.renderer.getPixelRatio() },
      agent: navigator.userAgent,
    };
    (window as any).mosaique.resultat = res;
    console.log('[mosaique] traversée terminée', JSON.stringify(bilan));
    if (params.has('bench')) afficherBilan(bilan);
  };
}

function afficherBilan(b: ReturnType<Hote['mesures']['arreter']>) {
  const el = document.getElementById('message')!;
  const c = b.charge;
  const pireTransition = b.transitions.reduce((m, t) => (t.imageMaxMs > m.imageMaxMs ? t : m), { imageMaxMs: 0, nom: '-', noeud: '' } as { imageMaxMs: number; nom: string; noeud?: string });
  el.innerHTML = `<b>Banc de traversée</b><br>${b.images} images en ${b.duree.toFixed(1)} s · ${b.fpsMoyen.toFixed(1)} i/s en moyenne<br>image la plus longue : ${b.imageMaxMs.toFixed(1)} ms · p99 ${b.p99Ms.toFixed(1)} ms<br>images &gt; 50 ms : ${b.imagesAuDela50ms} · &gt; 33 ms : ${b.imagesAuDela33ms}<br>pire transition : ${pireTransition.imageMaxMs.toFixed(1)} ms (${pireTransition.nom} ${pireTransition.noeud ?? ''})<br>charge max : ${(c.trianglesMax / 1e6).toFixed(2)} M triangles · ${c.appelsMax} appels · ${c.gpuMoMax.toFixed(1)} Mo GPU${c.tasMoMax ? ` · tas ${c.tasMoMax.toFixed(0)} Mo` : ''}<br>critère : 60 i/s de moyenne et aucune image &gt; 50 ms → <b>${b.fpsMoyen >= 58 && b.imagesAuDela50ms === 0 ? 'atteint' : 'non atteint'}</b>`;
  el.classList.add('visible');
}
