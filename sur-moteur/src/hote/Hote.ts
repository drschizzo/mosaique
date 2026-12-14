/**
 * Le sur-moteur (host). Il possède le rendu, le visiteur et les frontières :
 * - le nœud courant du visiteur est l'origine ; le voisinage est placé par le graphe ;
 * - le streaming suit le graphe (sol et lointain d'abord, détail ensuite, Worker avant le seuil) ;
 * - la passation entre régions est explicite (sortie / entree) ;
 * - la lumière est un champ qui dépend de la position ;
 * - les régions ne font que réagir, dans leur Worker.
 */
import * as THREE from 'three';
import type { Commande, Entrees, MessageVersHote, MessageVersRegion } from '@mosaique/protocole';
import { adoucir, lerpAngle, lerpHeure, lumierePourHeure, type Lumiere } from '../lumiere/ChampLumiere';
import { Chargeur, liberer } from '../monde/Chargeur';
import { Detail, octetsGeometrie } from '../monde/Detail';
import { appliquer, Graphe, inverser, type Voisin } from '../monde/Graphe';
import { Sol } from '../monde/Sol';
import type { Interactif, Monde, NoeudMonde, Vec3 } from '../monde/types';
import { Instances } from '../regions/Animations';
import { SandboxRegion, type SortieRegion } from '../regions/Sandbox';
import { Rendu } from '../rendu/Rendu';
import { Mesures } from '../mesures/Mesures';
import { Clavier, type Intention } from '../visiteur/Entrees';
import { HAUTEUR_YEUX, Visiteur, type Localisation, type MondePhysique } from '../visiteur/Visiteur';
import { Bus } from './Bus';

export interface OptionsHote {
  pixelRatio: number;
  ombres: boolean;
  tailleOmbre: number;
  /** Distance au seuil sous laquelle on précharge la région suivante et démarre son Worker. */
  distancePrechargement: number;
  /** Délai avant de suspendre une région devenue lointaine (s). */
  delaiSuspension: number;
  /** Délai avant de libérer le détail d'un nœud qui n'est plus voulu (s). */
  delaiDechargement: number;
  profondeurGraphe: number;
  /** Budget de téléversement GPU par image (octets) pour l'ajout étalé du détail. */
  budgetTeleversement: number;
  /** Budget de temps par image pour l'ajout du détail (ms). */
  budgetAjoutMs: number;
  /** Multiplie la portée des petits objets (herbe, fleurs…) ; 0 = portées du build. */
  facteurPortee: number;
}

export const OPTIONS_DEFAUT: OptionsHote = {
  pixelRatio: Math.min(devicePixelRatio, 1.5),
  ombres: true,
  tailleOmbre: 2048,
  distancePrechargement: 70,
  delaiSuspension: 4,
  delaiDechargement: 6,
  profondeurGraphe: 3,
  budgetTeleversement: 4 * 2 ** 20,
  budgetAjoutMs: 4,
  facteurPortee: 1,
};

type EtatChargement = 'non' | 'en-cours' | 'pret';

interface NoeudVivant {
  def: NoeudMonde;
  groupe: THREE.Group;
  sol?: Sol;
  etatSol: EtatChargement;
  detail?: THREE.Object3D;
  /** Détail en cours d'ajout ou ajouté (tuiles, portée, octets). */
  tuiles?: Detail;
  etatDetail: EtatChargement;
  /** Incrémenté à chaque déchargement : un chargement en vol d'une génération passée est abandonné. */
  generation: number;
  /** Dernier instant où le détail était voulu. */
  derniereVoulu: number;
  lointain?: THREE.Object3D;
  etatLointain: EtatChargement;
  instances?: Instances;
  /** Dernière commande par (cible, propriété) : rejouée si le détail est rechargé. */
  historique: Map<string, { c: Commande; temps: number }>;
}

export interface EvenementHote {
  temps: number;
  type: 'passation' | 'worker-demarre' | 'worker-suspendu' | 'detail-pret' | 'detail-libere' | 'detail-visible' | 'evenement' | 'commande-inconnue' | 'erreur';
  noeud?: string;
  details?: unknown;
}

export interface Pilote {
  intention(h: Hote, dt: number): Intention | null;
}

const arrondir = (v: number, d = 100) => Math.round(v * d) / d;

export class Hote implements MondePhysique {
  readonly graphe: Graphe;
  readonly rendu: Rendu;
  readonly visiteur = new Visiteur();
  readonly clavier: Clavier;
  readonly chargeur: Chargeur;
  readonly mesures = new Mesures();
  readonly bus: Bus;
  readonly noeuds = new Map<string, NoeudVivant>();
  readonly sandboxes = new Map<string, SandboxRegion>();
  readonly etatsSauves = new Map<string, unknown>();
  readonly ticks = new Map<string, number>();
  readonly etatMonde = new Map<string, unknown>();
  readonly evenements: EvenementHote[] = [];
  /** Tous les messages envoyés à chaque région, à travers les suspensions : de quoi rejouer la session. */
  readonly journaux = new Map<string, MessageVersRegion[]>();
  /** Empreinte d'état renvoyée par chaque région à sa dernière suspension. */
  readonly empreintesSuspension = new Map<string, string>();
  /** Contrôles faits à chaque image (critères du prototype). */
  readonly controles = { imagesDetailEtrangerVisible: 0, exemples: [] as string[] };
  readonly chargements: {
    noeud: string;
    fichier: string;
    octets: number;
    telechargementMs: number;
    analyseMs: number;
    ajoutMs: number;
    temps: number;
    /** Ajout étalé : nombre d'images, plus long ajout sur une image (ms), octets GPU téléversés. */
    images?: number;
    ajoutMaxMs?: number;
    octetsGpu?: number;
    tempsFin?: number;
  }[] = [];
  /** Détails en cours d'ajout étalé, par ordre d'arrivée. */
  private etalements: { nv: NoeudVivant; ordonne: boolean; images: number; ajoutMs: number; ajoutMaxMs: number; mesure: Hote['chargements'][number] }[] = [];
  private actions = new Map<string, Entrees['actions']>();
  private derniereVue = new Map<string, number>();
  courant: string;
  placements = new Map<string, Voisin>();
  temps = 0;
  private accumulateur = 0;
  private ajouts: (() => void)[] = [];
  pilote: Pilote | null = null;
  lumiere: Lumiere;
  interactifProche: { region: string; i: Interactif } | null = null;
  enPause = false;
  private derniereImage = 0;
  /** Images rendues à pas fixe (capture vidéo) au lieu du temps réel. */
  pasFixe: number | null = null;
  surImage: ((h: Hote) => void) | null = null;

  constructor(canvas: HTMLCanvasElement, readonly monde: Monde, readonly base: string, readonly options: OptionsHote = OPTIONS_DEFAUT) {
    this.graphe = new Graphe(monde);
    this.rendu = new Rendu(canvas, options);
    this.clavier = new Clavier(canvas);
    this.chargeur = new Chargeur(base);
    const decl: Record<string, { emet: string[]; ecoute: string[] }> = {};
    for (const n of Object.values(monde.noeuds)) if (n.manifeste) decl[n.id] = n.manifeste.evenements;
    this.bus = new Bus(decl);
    for (const n of Object.values(monde.noeuds)) {
      const groupe = new THREE.Group();
      groupe.name = n.id;
      groupe.visible = false;
      this.rendu.monde.add(groupe);
      this.noeuds.set(n.id, { def: n, groupe, etatSol: 'non', etatDetail: 'non', generation: 0, derniereVoulu: 0, etatLointain: 'non', historique: new Map() });
    }
    this.courant = monde.depart.region;
    this.lumiere = lumierePourHeure(monde.heure, 0);
    window.addEventListener('resize', () => this.rendu.redimensionner());
  }

  // ------------------------------------------------------------------ démarrage

  /** Charge le nœud de départ (sol, détail, Worker) et pose le visiteur. Seul moment avec écran d'attente. */
  async demarrer(): Promise<void> {
    const depart = this.graphe.noeud(this.courant);
    this.placements = this.graphe.placer(this.courant, this.options.profondeurGraphe);
    this.appliquerPlacements();
    const n = this.noeuds.get(this.courant)!;
    await Promise.all([this.chargerSol(n), this.chargerDetail(n)]);
    for (const f of this.ajouts.splice(0)) f();
    while (this.etalements.length) this.etaler(Infinity, Infinity);
    const p = depart.depart!;
    this.visiteur.placer(p.pos[0], n.sol!.hauteur(p.pos[0], p.pos[2]), p.pos[2], Math.atan2(-p.dir[0], -p.dir[2]));
    this.mettreAJourCamera();
    this.rendu.prechauffer();
    this.demarrerRegion(this.courant);
    this.entree(this.courant, null);
    this.streaming();
    this.lumiere = this.champLumiere();
    this.rendu.appliquerLumiere(this.lumiere);
  }

  boucle = (t: number) => {
    requestAnimationFrame(this.boucle);
    const dtMs = this.derniereImage ? t - this.derniereImage : 16.7;
    this.derniereImage = t;
    if (this.pasFixe === null) this.image(Math.min(dtMs / 1000, 0.1), dtMs);
  };

  /** Une image : physique, passation, ticks, streaming, lumière, rendu. */
  image(dt: number, dtMs = dt * 1000) {
    this.mesures.image(dtMs);
    if (!this.enPause) {
      this.temps += dt;
      const intention = this.pilote?.intention(this, dt) ?? this.clavier.lire();
      const loc = this.visiteur.pas(dt, intention, this, this.courant);
      if (loc.noeud !== this.courant) this.passer(loc);
      this.interactifProche = this.chercherInteractif();
      if (intention.utiliser && this.interactifProche) {
        const { region, i } = this.interactifProche;
        if (!this.actions.has(region)) this.actions.set(region, []);
        this.actions.get(region)!.push({ type: 'utiliser', cible: i.id });
      }
      this.accumulateur += dt;
      const pas = 1 / this.monde.tickHz;
      let n = 0;
      while (this.accumulateur >= pas && n++ < 4) {
        this.accumulateur -= pas;
        this.tick(pas);
      }
      if (n >= 4) this.accumulateur = 0;
    }
    this.streaming();
    const ajout = this.ajouts.shift();
    if (ajout) ajout();
    this.etaler(this.options.budgetTeleversement, this.options.budgetAjoutMs);
    this.controler();
    for (const nv of this.noeuds.values()) if (nv.tuiles && nv.detail?.visible && nv.groupe.visible) nv.tuiles.appliquerPortee(this.rendu.camera.position);
    for (const nv of this.noeuds.values()) nv.instances?.mettreAJour(this.temps);
    this.lumiere = this.champLumiere();
    this.rendu.appliquerLumiere(this.lumiere);
    this.mettreAJourCamera();
    this.rendu.dessiner();
    const info = this.rendu.renderer.info;
    this.mesures.echantillon({
      t: this.temps,
      dtMs,
      triangles: info.render.triangles,
      appels: info.render.calls,
      gpuOctets: this.memoireGpu().total,
      geometries: info.memory.geometries,
      tasOctets: Mesures.tas(),
      noeud: this.courant,
    });
    this.surImage?.(this);
  }

  private mettreAJourCamera() {
    const c = this.rendu.camera;
    c.position.set(this.visiteur.x, this.visiteur.oeil, this.visiteur.z);
    c.rotation.set(this.visiteur.pitch, this.visiteur.yaw, 0);
    this.rendu.suivreOmbre(c.position);
  }

  // ------------------------------------------------------------- monde physique

  localiser(x: number, z: number, rayon: number): Localisation | null {
    const essayer = (id: string): Localisation | null => {
      const nv = this.noeuds.get(id);
      const pl = this.placements.get(id);
      if (!nv?.sol || !pl) return null;
      const inv = inverser(pl.placement);
      const p = appliquer(inv, [x, 0, z]);
      if (!nv.sol.dans(p[0], p[2])) return null;
      const [qx, qz] = nv.sol.repousser(p[0], p[2], rayon);
      if (!nv.sol.dans(qx, qz)) return null;
      const h = nv.sol.hauteur(qx, qz);
      const r = appliquer(pl.placement, [qx, h, qz]);
      return { noeud: id, x: r[0], z: r[2], sol: r[1] };
    };
    const ici = essayer(this.courant);
    if (ici) return ici;
    for (const [id, v] of this.placements) if (id !== this.courant && v.distance <= 1) {
      const l = essayer(id);
      if (l) return l;
    }
    return null;
  }

  /** Passation : le visiteur change de nœud. Sortie, entrée, puis changement d'origine. */
  private passer(loc: Localisation) {
    const de = this.courant;
    const vers = loc.noeud;
    const arete = this.graphe.voisins.get(de)!.find((v) => v.noeud === vers)!;
    const pl = this.placements.get(vers)!.placement;
    // sortie de l'ancienne région
    if (this.graphe.noeud(de).type === 'region') this.sandboxes.get(de)?.envoyer({ t: 'sortie', seuil: arete.portIci });
    // changement d'origine
    const local = appliquer(inverser(pl), [loc.x, loc.sol, loc.z]);
    this.visiteur.reraciner(local[0], local[2], local[1], pl.theta);
    this.courant = vers;
    this.placements = this.graphe.placer(vers, this.options.profondeurGraphe);
    this.appliquerPlacements();
    this.journaliser({ type: 'passation', noeud: vers, details: { de, vers, seuil: arete.portLa } });
    if (this.graphe.noeud(vers).type === 'region') this.entree(vers, arete.portLa);
  }

  /**
   * Téléportation brute (outil de débogage, jalon 3) : sortie de la région courante,
   * chargement de la cible, entrée par son seuil. La traversée à pied la remplace.
   */
  async teleporter(region: string, seuil?: string) {
    const de = this.courant;
    const defDe = this.graphe.noeud(de);
    if (defDe.type === 'region') this.sandboxes.get(de)?.envoyer({ t: 'sortie', seuil: Object.keys(defDe.ports)[0] });
    const def = this.graphe.noeud(region);
    const port = seuil ?? Object.keys(def.ports)[0];
    this.courant = region;
    this.placements = this.graphe.placer(region, this.options.profondeurGraphe);
    this.appliquerPlacements();
    const nv = this.noeuds.get(region)!;
    if (nv.etatSol !== 'pret') await this.chargerSol(nv);
    const p = def.ports[port];
    const x = p.pos[0] - p.dir[0] * 4;
    const z = p.pos[2] - p.dir[2] * 4;
    this.visiteur.placer(x, nv.sol!.hauteur(x, z), z, Math.atan2(p.dir[0], p.dir[2]));
    this.journaliser({ type: 'passation', noeud: region, details: { de, vers: region, seuil: port, teleportation: true } });
    if (def.type === 'region') this.entree(region, port);
  }

  private entree(region: string, seuil: string | null) {
    if (!seuil) return;
    const sb = this.sandboxes.get(region);
    if (!sb) this.demarrerRegion(region);
    this.sandboxes.get(region)!.envoyer({ t: 'entree', seuil, visiteur: this.vueVisiteur() });
  }

  private vueVisiteur() {
    return {
      pos: [arrondir(this.visiteur.x), arrondir(this.visiteur.pied), arrondir(this.visiteur.z)] as Vec3,
      dir: [arrondir(-Math.sin(this.visiteur.yaw), 1000), 0, arrondir(-Math.cos(this.visiteur.yaw), 1000)] as Vec3,
    };
  }

  private appliquerPlacements() {
    for (const [id, nv] of this.noeuds) {
      const v = this.placements.get(id);
      if (!v) {
        nv.groupe.visible = false;
        continue;
      }
      nv.groupe.position.set(...v.placement.t);
      nv.groupe.rotation.set(0, v.placement.theta, 0);
      nv.groupe.updateMatrixWorld(true);
    }
  }

  // ------------------------------------------------------------------ streaming

  /** Abscisse 0..1 du visiteur le long de l'axe d'une marche ou d'une terra incognita. */
  progression(id: string): number {
    const def = this.graphe.noeud(id);
    const axe = def.chemins['Axe'];
    const pl = this.placements.get(id);
    if (!axe || !pl) return 0;
    const p = appliquer(inverser(pl.placement), [this.visiteur.x, 0, this.visiteur.z]);
    let meilleur = Infinity;
    let s = 0;
    let cumul = 0;
    const longueurs: number[] = [];
    for (let i = 0; i < axe.length - 1; i++) longueurs.push(Math.hypot(axe[i + 1][0] - axe[i][0], axe[i + 1][2] - axe[i][2]));
    const total = longueurs.reduce((a, b) => a + b, 0);
    for (let i = 0; i < axe.length - 1; i++) {
      const [ax, , az] = axe[i];
      const [bx, , bz] = axe[i + 1];
      const l2 = longueurs[i] ** 2 || 1e-9;
      const t = Math.min(1, Math.max(0, ((p[0] - ax) * (bx - ax) + (p[2] - az) * (bz - az)) / l2));
      const d = Math.hypot(p[0] - (ax + t * (bx - ax)), p[2] - (az + t * (bz - az)));
      if (d < meilleur) {
        meilleur = d;
        s = (cumul + t * longueurs[i]) / total;
      }
      cumul += longueurs[i];
    }
    return s;
  }

  /** Distance horizontale du visiteur au port `port` du nœud courant. */
  private distancePort(port: string): number {
    const p = this.graphe.noeud(this.courant).ports[port].pos;
    return Math.hypot(p[0] - this.visiteur.x, p[2] - this.visiteur.z);
  }

  /** Ce que le visiteur doit voir en détail, ce qu'on précharge, quels Workers tournent. */
  politique(): { detailVisible: Set<string>; detailVoulu: Set<string>; workers: Set<string> } {
    const visible = new Set<string>([this.courant]);
    const voulu = new Set<string>([this.courant]);
    const courant = this.graphe.noeud(this.courant);
    for (const [id, v] of this.placements) {
      if (v.distance !== 1) continue;
      const n = this.graphe.noeud(id);
      if (n.type !== 'region') {
        // les marches et les terra incognita voisines sont toujours en détail : ce sont les liants
        visible.add(id);
        voulu.add(id);
        // au-delà de la marche : préchargement à l'approche du seuil
        if (courant.type === 'region' && this.distancePort(this.graphe.voisins.get(this.courant)!.find((x) => x.noeud === id)!.portIci) < this.options.distancePrechargement) {
          for (const [id2, v2] of this.placements) if (v2.distance === 2 && v2.via?.parent === id) voulu.add(id2);
        }
      } else {
        voulu.add(id);
        // depuis une marche : la région d'arrivée remplace son lointain passé le point de bascule (gorge)
        if (courant.type !== 'region') {
          const s = this.progression(this.courant);
          const bascule = courant.bascule ?? 0.5;
          const cote = this.graphe.voisins.get(this.courant)!.find((x) => x.noeud === id)!.portIci;
          if ((cote === 'a' && s <= bascule) || (cote === 'b' && s >= bascule)) visible.add(id);
        }
      }
    }
    const workers = new Set<string>();
    for (const id of voulu) if (this.graphe.noeud(id).type === 'region') workers.add(id);
    return { detailVisible: visible, detailVoulu: voulu, workers };
  }

  private streaming() {
    const { detailVisible, detailVoulu, workers } = this.politique();
    for (const [id, nv] of this.noeuds) {
      const v = this.placements.get(id);
      const proche = v !== undefined && v.distance <= 2;
      if (proche && nv.etatSol === 'non') this.chargerSol(nv);
      if (proche && nv.etatLointain === 'non' && nv.def.type === 'region') this.chargerLointain(nv);
      if (detailVoulu.has(id)) {
        nv.derniereVoulu = this.temps;
        if (nv.etatDetail === 'non') this.chargerDetail(nv);
      } else if (nv.etatDetail !== 'non' && (!proche || this.temps - nv.derniereVoulu > this.options.delaiDechargement)) this.dechargerDetail(nv);
      // visibilité : détail si voulu visible et prêt, sinon lointain
      nv.groupe.visible = proche;
      const montrerDetail = detailVisible.has(id) && nv.etatDetail === 'pret';
      if (nv.detail) {
        if (montrerDetail && !nv.detail.visible) this.journaliser({ type: 'detail-visible', noeud: id });
        nv.detail.visible = montrerDetail;
      }
      if (nv.lointain) nv.lointain.visible = !montrerDetail && proche && id !== this.courant;
    }
    // Workers : démarrer ce qui est voulu, suspendre ce qui ne l'est plus depuis un moment
    if (this.enPause) return;
    for (const id of workers) {
      this.derniereVue.set(id, this.temps);
      if (!this.sandboxes.has(id)) this.demarrerRegion(id);
    }
    for (const [id, sb] of this.sandboxes) {
      if (workers.has(id) || sb.etat === 'suspension') continue;
      if (this.temps - (this.derniereVue.get(id) ?? 0) > this.options.delaiSuspension) this.suspendreRegion(id);
    }
  }

  private async chargerSol(nv: NoeudVivant) {
    nv.etatSol = 'en-cours';
    nv.sol = new Sol(nv.def, await this.chargeur.sol(nv.def));
    nv.etatSol = 'pret';
  }

  /** Critère : depuis l'intérieur d'une région, on ne voit des autres régions que leur lointain. */
  private controler() {
    if (this.graphe.noeud(this.courant).type !== 'region') return;
    for (const [id, nv] of this.noeuds) {
      if (id === this.courant || nv.def.type !== 'region' || !nv.groupe.visible || !nv.detail?.visible) continue;
      this.controles.imagesDetailEtrangerVisible++;
      if (this.controles.exemples.length < 5) this.controles.exemples.push(`${this.temps.toFixed(2)} s : détail de ${id} visible depuis ${this.courant}`);
    }
  }

  private async mesurer(nv: NoeudVivant, fichier: string) {
    const t0 = performance.now();
    const { scene, octets, telechargementMs } = await this.chargeur.glbMesure(nv.def, fichier);
    return { scene, mesure: { noeud: nv.def.id, fichier, octets, telechargementMs, analyseMs: performance.now() - t0 - telechargementMs, ajoutMs: 0, temps: this.temps } };
  }

  private async chargerLointain(nv: NoeudVivant) {
    nv.etatLointain = 'en-cours';
    const { scene: g, mesure } = await this.mesurer(nv, 'lointain.glb');
    this.rendu.materiaux.adopter(g);
    let octets = 0;
    g.traverse((o) => {
      if (!(o as THREE.Mesh).isMesh) return;
      (o as THREE.Mesh).castShadow = false;
      octets += octetsGeometrie((o as THREE.Mesh).geometry);
    });
    g.userData.octets = octets;
    g.visible = false;
    this.ajouts.push(() => {
      const t0 = performance.now();
      nv.groupe.add(g);
      this.rendu.chaufferObjet(g);
      nv.lointain = g;
      nv.etatLointain = 'pret';
      this.chargements.push({ ...mesure, ajoutMs: performance.now() - t0 });
    });
  }

  private async chargerDetail(nv: NoeudVivant) {
    nv.etatDetail = 'en-cours';
    const generation = nv.generation;
    const { scene: g, mesure } = await this.mesurer(nv, 'detail.glb');
    if (nv.generation !== generation) return void liberer(g);
    this.rendu.materiaux.adopter(g);
    const t0 = performance.now();
    const d = new Detail(g);
    if (this.options.facteurPortee !== 1) for (const m of d.morceaux) if (m.portee !== undefined) m.portee *= this.options.facteurPortee;
    g.visible = false;
    nv.groupe.add(g);
    nv.tuiles = d;
    const m = { ...mesure, analyseMs: mesure.analyseMs + performance.now() - t0, octetsGpu: d.octets };
    this.etalements.push({ nv, ordonne: false, images: 0, ajoutMs: 0, ajoutMaxMs: 0, mesure: m });
  }

  /**
   * Ajout étalé du détail : quelques tuiles par image, téléversées sans être dessinées.
   * Le nœud courant passe en premier ; les tuiles proches du visiteur d'abord.
   */
  private etaler(budgetOctets: number, budgetMs: number) {
    if (!this.etalements.length) return;
    this.etalements.sort((a, b) => (this.placements.get(a.nv.def.id)?.distance ?? 9) - (this.placements.get(b.nv.def.id)?.distance ?? 9));
    const e = this.etalements[0];
    const { nv } = e;
    const d = nv.tuiles!;
    const t0 = performance.now();
    if (!e.ordonne) {
      const pl = this.placements.get(nv.def.id);
      const ici = pl ? appliquer(inverser(pl.placement), [this.visiteur.x, 0, this.visiteur.z]) : null;
      d.ordonner(ici ? [ici[0], ici[2]] : null);
      e.ordonne = true;
    }
    // morceau par morceau : le temps compté inclut le téléversement réel
    let octets = 0;
    do {
      const { objets, octets: o } = d.ajouterSuivants(0, 0);
      this.rendu.televerser(objets);
      octets += o;
    } while (!d.complet && octets < budgetOctets && performance.now() - t0 < budgetMs);
    const dt = performance.now() - t0;
    e.images++;
    e.ajoutMs += dt;
    e.ajoutMaxMs = Math.max(e.ajoutMaxMs, dt);
    if (!d.complet) return;
    this.etalements.shift();
    nv.detail = d.racine;
    nv.instances = new Instances(d.racine, this.rendu.materiaux.get('balise'), this.rendu.materiaux.halo);
    for (const { c, temps } of nv.historique.values()) nv.instances.appliquer(c, temps);
    nv.etatDetail = 'pret';
    this.chargements.push({ ...e.mesure, ajoutMs: e.ajoutMs, images: e.images, ajoutMaxMs: e.ajoutMaxMs, tempsFin: this.temps });
    this.journaliser({ type: 'detail-pret', noeud: nv.def.id, details: { images: e.images, octetsGpu: d.octets, triangles: d.triangles } });
  }

  private dechargerDetail(nv: NoeudVivant) {
    nv.generation++;
    if (nv.etatDetail === 'pret') this.journaliser({ type: 'detail-libere', noeud: nv.def.id, details: { octetsGpu: nv.tuiles?.octets ?? 0 } });
    this.etalements = this.etalements.filter((e) => e.nv !== nv);
    if (nv.tuiles) {
      for (const m of nv.tuiles.morceaux) liberer(m.objet);
      liberer(nv.tuiles.racine);
    }
    if (nv.detail) liberer(nv.detail);
    nv.detail = undefined;
    nv.tuiles = undefined;
    nv.instances = undefined;
    nv.etatDetail = 'non';
  }

  /** Octets GPU de géométrie résidents (détails ajoutés ou en cours, lointains). */
  memoireGpu(): { total: number; parNoeud: Record<string, number> } {
    const parNoeud: Record<string, number> = {};
    let total = 0;
    for (const [id, nv] of this.noeuds) {
      const n = (nv.tuiles?.octets ?? 0) + ((nv.lointain?.userData.octets as number) ?? 0);
      if (n) parNoeud[id] = n;
      total += n;
    }
    return { total, parNoeud };
  }

  // -------------------------------------------------------------------- régions

  private demarrerRegion(id: string) {
    const def = this.graphe.noeud(id);
    if (!this.journaux.has(id)) this.journaux.set(id, []);
    const sb = new SandboxRegion(def, this.chargeur.urlAbsolue(def, 'comportement.js'), (s) => this.recevoir(s), this.temps, this.journaux.get(id));
    this.sandboxes.set(id, sb);
    sb.envoyer({
      t: 'init',
      manifeste: def.manifeste!,
      etat: this.etatsSauves.get(id) ?? null,
      contexte: { protocole: this.monde.protocole, graine: (this.monde.graine * 2654435761 + hashTexte(id)) >>> 0, tickHz: this.monde.tickHz, lectures: { 'monde.heure': this.monde.heure } },
    });
    for (const e of this.bus.aLivrer(id)) sb.envoyer({ t: 'evenement', nom: e.nom, donnees: e.donnees, source: e.source });
    sb.envoyer({ t: 'ambiance', ambiance: { heure: Math.round(this.heureRegion(def) * 100) / 100, meteo: 'clair', saison: 'ete' } });
    this.journaliser({ type: 'worker-demarre', noeud: id, details: { pos: [this.visiteur.x, this.visiteur.z], courant: this.courant } });
  }

  private async suspendreRegion(id: string) {
    const sb = this.sandboxes.get(id)!;
    const { etat, empreinte } = await sb.suspendre();
    this.etatsSauves.set(id, etat);
    this.empreintesSuspension.set(id, empreinte);
    if (this.sandboxes.get(id) === sb) this.sandboxes.delete(id);
    this.journaliser({ type: 'worker-suspendu', noeud: id });
  }

  private tick(dt: number) {
    for (const [id, sb] of this.sandboxes) {
      if (sb.etat === 'suspension' || sb.etat === 'arretee') continue;
      const n = (this.ticks.get(id) ?? 0) + 1;
      this.ticks.set(id, n);
      const entrees: Entrees = { actions: this.actions.get(id) ?? [] };
      if (this.courant === id) entrees.visiteur = this.vueVisiteur();
      this.actions.delete(id);
      sb.envoyer({ t: 'tick', n, dt: Math.round(dt * 1e6) / 1e6, entrees });
    }
  }

  private recevoir({ region, message }: SortieRegion) {
    const m = message as MessageVersHote;
    if (m.t === 'erreur') return this.journaliser({ type: 'erreur', noeud: region, details: m.message });
    if (m.t !== 'sortie-tick') return;
    const nv = this.noeuds.get(region)!;
    for (const c of m.commandes) {
      const cle = c.op === 'creer' || c.op === 'supprimer' ? `${c.id}|${c.op}` : `${c.cible}|${c.op === 'animer' ? c.animation.propriete : c.propriete}`;
      nv.historique.set(cle, { c, temps: this.temps });
      if (nv.instances) {
        const avant = nv.instances.inconnues;
        nv.instances.appliquer(c, this.temps);
        if (nv.instances.inconnues > avant) this.journaliser({ type: 'commande-inconnue', noeud: region, details: c });
      }
    }
    for (const [k, v] of Object.entries(m.ecritures)) this.etatMonde.set(k, v);
    for (const e of m.evenements) {
      const ev = this.bus.emettre(region, e.nom, e.donnees, this.temps);
      if (!ev) continue;
      this.journaliser({ type: 'evenement', noeud: region, details: { nom: e.nom, donnees: e.donnees } });
      for (const [id, sb] of this.sandboxes) {
        if (id === region || sb.etat === 'suspension') continue;
        for (const x of this.bus.aLivrer(id)) sb.envoyer({ t: 'evenement', nom: x.nom, donnees: x.donnees, source: x.source });
      }
    }
  }

  private chercherInteractif(): { region: string; i: Interactif } | null {
    const def = this.graphe.noeud(this.courant);
    if (def.type !== 'region') return null;
    let meilleur: Interactif | null = null;
    let dMin = Infinity;
    const fx = -Math.sin(this.visiteur.yaw);
    const fz = -Math.cos(this.visiteur.yaw);
    for (const i of def.interactifs) {
      const dx = i.position[0] - this.visiteur.x;
      const dz = i.position[2] - this.visiteur.z;
      const d = Math.hypot(dx, dz);
      if (d > i.portee || d > dMin) continue;
      if (d > 0.8 && (dx * fx + dz * fz) / d < 0.3) continue; // il faut regarder vers l'objet
      meilleur = i;
      dMin = d;
    }
    return meilleur ? { region: this.courant, i: meilleur } : null;
  }

  // -------------------------------------------------------------------- lumière

  heureRegion(def: NoeudMonde): number {
    return def.ambiance?.heure === 'imposee' && def.ambiance.valeur !== undefined ? def.ambiance.valeur : this.monde.heure;
  }

  private lumiereRegion(id: string): { heure: number; azimut: number; brume: number } {
    const def = this.graphe.noeud(id);
    const pl = this.placements.get(id)?.placement.theta ?? 0;
    const az = (((def.ambiance as any)?.soleilAzimut ?? 200) * Math.PI) / 180;
    return { heure: this.heureRegion(def), azimut: az + pl, brume: def.ambiance?.brume ?? 0.1 };
  }

  /** Le champ : heure, azimut et brume à la position du visiteur. */
  champLumiere(): Lumiere {
    const def = this.graphe.noeud(this.courant);
    if (def.type === 'region') {
      const l = this.lumiereRegion(this.courant);
      return lumierePourHeure(l.heure, l.azimut, l.brume);
    }
    const s = this.progression(this.courant);
    const bouts = this.graphe.voisins.get(this.courant)!;
    const a = bouts.find((b) => b.portIci === 'a');
    const b = bouts.find((b) => b.portIci === 'b');
    const la = a && this.placements.has(a.noeud) ? this.lumiereRegion(a.noeud) : null;
    if (def.type === 'terra' || !b || !la) {
      const base = la ?? { heure: this.monde.heure, azimut: 0, brume: 0.2 };
      // terra incognita : la brume monte jusqu'à tout effacer
      return lumierePourHeure(base.heure, base.azimut, Math.min(1, base.brume + adoucir((s - 0.08) * 1.25) * 0.85));
    }
    const lb = this.placements.has(b.noeud) ? this.lumiereRegion(b.noeud) : la;
    const k = adoucir((s - 0.15) / 0.7);
    const col = Math.sin(Math.PI * s) ** 2 * 0.45; // la brume du col, au plus épais dans la gorge
    return lumierePourHeure(lerpHeure(la.heure, lb.heure, k), lerpAngle(la.azimut, lb.azimut, k), la.brume + (lb.brume - la.brume) * k + col);
  }

  /** Fin de session : suspend toutes les régions actives, renvoie l'empreinte finale de chacune. */
  async terminer(): Promise<Record<string, string>> {
    this.enPause = true;
    await Promise.all([...this.sandboxes.keys()].filter((id) => this.sandboxes.get(id)!.etat !== 'suspension').map((id) => this.suspendreRegion(id)));
    return Object.fromEntries(this.empreintesSuspension);
  }

  // ------------------------------------------------------------------- journal

  journaliser(e: Omit<EvenementHote, 'temps'>) {
    this.evenements.push({ temps: Math.round(this.temps * 1000) / 1000, ...e });
  }

  /** Position du visiteur dans le repère d'un nœud placé. */
  positionDans(id: string): Vec3 | null {
    const pl = this.placements.get(id);
    if (!pl) return null;
    return appliquer(inverser(pl.placement), [this.visiteur.x, this.visiteur.pied, this.visiteur.z]);
  }

  hauteurYeux() {
    return HAUTEUR_YEUX;
  }
}

function hashTexte(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}
