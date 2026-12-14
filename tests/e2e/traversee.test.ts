/**
 * Traversée scriptée A → B → A dans un vrai navigateur (Chromium, WebGL),
 * puis rejeu des sessions de chaque région dans Node.
 *
 * Critères du prototype 1 vérifiés ici :
 * - aller-retour A → B → A à pied, sans téléportation ni écran de chargement ;
 * - le Worker de B démarre avant que le visiteur atteigne son seuil ;
 * - depuis l'intérieur d'une région, on ne voit des autres que leur lointain ;
 * - sonner la cloche dans A allume les balises de B (événement seulement) ;
 * - le rejeu d'une session enregistrée donne la même empreinte d'état.
 * La fluidité est mesurée et rapportée, mais pas exigée ici : le navigateur de
 * test rend en logiciel (SwiftShader). Le seuil se valide sur la machine de référence.
 */
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createServer, type ViteDevServer } from 'vite';
import { chromium, type Browser } from 'playwright';
import { creerExecuteur, empreinteEtat, type MessageVersRegion } from '../../protocole/src';

const RACINE = resolve(__dirname, '../..');
const RESULTATS = resolve(RACINE, 'tests/resultats');
let serveur: ViteDevServer;
let navigateur: Browser;
let res: any;

beforeAll(async () => {
  if (!existsSync(resolve(RACINE, 'dist/monde/monde.json'))) throw new Error('monde absent : lancer `npm run monde` avant les tests de bout en bout');
  serveur = await createServer({ configFile: resolve(RACINE, 'sur-moteur/vite.config.ts'), root: resolve(RACINE, 'sur-moteur'), server: { port: 5199, strictPort: false }, logLevel: 'error' });
  await serveur.listen();
  navigateur = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await navigateur.newPage({ viewport: { width: 960, height: 540 } });
  const erreurs: string[] = [];
  page.on('pageerror', (e) => erreurs.push(e.message));
  const url = serveur.resolvedUrls!.local[0];
  await page.goto(`${url}?auto&pilote=traversee&vitesse=2`);
  await page.waitForFunction(() => (window as any).mosaique?.resultat, null, { timeout: 28 * 60_000, polling: 1000 });
  res = await page.evaluate(() => (window as any).mosaique.resultat);
  res.erreursPage = erreurs;
  mkdirSync(RESULTATS, { recursive: true });
  writeFileSync(resolve(RESULTATS, 'traversee.json'), JSON.stringify(res, null, 1));
}, 30 * 60_000);

afterAll(async () => {
  await navigateur?.close();
  await serveur?.close();
});

const passations = () => res.evenements.filter((e: any) => e.type === 'passation');
const premier = (type: string, noeud: string) => res.evenements.find((e: any) => e.type === type && e.noeud === noeud);

describe('traversée A → B → A', () => {
  it('se termine sans erreur ni blocage', () => {
    expect(res.erreursPage).toEqual([]);
    expect(res.pilote.fini).toBe(true);
    expect(res.pilote.bloque).toBe(false);
    expect(res.evenements.filter((e: any) => e.type === 'erreur')).toEqual([]);
  });

  it('passe de A à B et revient, à pied, par la marche', () => {
    const suite = passations().map((e: any) => e.noeud);
    expect(suite).toEqual(['foret-canyon', 'canyon', 'foret-canyon', 'foret']);
    expect(passations().some((e: any) => e.details.teleportation)).toBe(false);
  });

  it('démarre le Worker de B avant que le visiteur atteigne son seuil', () => {
    const worker = premier('worker-demarre', 'canyon');
    const entreeB = passations().find((e: any) => e.noeud === 'canyon');
    expect(worker.temps).toBeLessThan(entreeB.temps);
    // et même avant d'entrer dans la marche : préchargement depuis A
    expect(worker.details.courant).toBe('foret');
    // le détail de B est prêt avant d'arriver au point de bascule
    expect(premier('detail-pret', 'canyon').temps).toBeLessThan(entreeB.temps);
  });

  it('ne montre jamais, depuis une région, le détail d’une autre', () => {
    expect(res.controles.exemples).toEqual([]);
    expect(res.controles.imagesDetailEtrangerVisible).toBe(0);
  });

  it('allume les balises de B quand la cloche sonne dans A, par un événement seulement', () => {
    expect(res.bus.map((e: any) => [e.source, e.nom])).toEqual([['foret', 'cloche.sonnee']]);
    expect(res.ecritures['foret.cloche.coups']).toBe(1);
    expect(res.ecritures['canyon.balises.allumees']).toBe(true);
    const etatB = res.etatsSauves.canyon.region;
    expect(etatB.allumees).toBe(true);
    // le canyon n'a reçu de la forêt que l'événement public
    const versB = res.journaux.canyon.filter((m: any) => m.t === 'evenement');
    expect(versB.map((m: any) => m.nom)).toEqual(['cloche.sonnee']);
  });

  it('rapporte la fluidité (référence : 60 i/s, aucune image > 50 ms sur la machine cible)', () => {
    const b = res.bilan;
    console.log(`[mesure] ${res.gpu} · ${b.images} images · ${b.fpsMoyen.toFixed(1)} i/s · max ${b.imageMaxMs.toFixed(0)} ms · p99 ${b.p99Ms.toFixed(0)} ms`);
    for (const c of res.chargements)
      console.log(`[chargement] ${c.noeud}/${c.fichier} ${(c.octets / 1e6).toFixed(2)} Mo · décodage (Worker) ${c.analyseMs.toFixed(0)} ms · ajout ${c.ajoutMs.toFixed(0)} ms${c.images ? ` en ${c.images} images (max ${c.ajoutMaxMs.toFixed(1)} ms/image) · ${(c.octetsGpu / 2 ** 20).toFixed(1)} Mo GPU` : ''}`);
    for (const t of b.transitions) console.log(`[transition] ${t.temps.toFixed(1)} s ${t.nom} ${t.noeud ?? ''} : max ${t.imageMaxMs.toFixed(0)} ms · ${(t.trianglesMax / 1e6).toFixed(2)} M tri · ${t.gpuMoMax.toFixed(1)} Mo`);
    expect(b.images).toBeGreaterThan(100);
  });
});

describe('charge : un test significatif pour la mémoire et le GPU', () => {
  it('les deux régions sont lourdes (le test ne passe pas sur des décors vides)', () => {
    const n = res.chargesNoeuds;
    for (const id of ['foret', 'canyon']) {
      expect(n[id].triangles.detail).toBeGreaterThan(2_500_000); // instances comprises
      expect(n[id].triangles.uniques).toBeGreaterThan(350_000);
      expect(n[id].charge.gpuOctets).toBeGreaterThan(8 * 2 ** 20);
      expect(n[id].charge.instances).toBeGreaterThan(20_000);
    }
    // ce qui a réellement été dessiné : plus d'un million de triangles par image au pic
    expect(res.bilan.charge.trianglesMax).toBeGreaterThan(1_000_000);
    // pendant la passation forêt → marche → canyon, les deux régions sont en mémoire en même temps
    const entreeB = res.bilan.transitions.find((t: any) => t.nom === 'passation' && t.noeud === 'canyon');
    expect(entreeB.gpuMoMax).toBeGreaterThan(18);
    console.log(`[charge] pic ${(res.bilan.charge.trianglesMax / 1e6).toFixed(2)} M triangles · ${res.bilan.charge.appelsMax} appels · ${res.bilan.charge.gpuMoMax.toFixed(1)} Mo GPU · tas ${res.bilan.charge.tasMoMax?.toFixed(0)} Mo`);
  });

  it('étale l’ajout du détail sur plusieurs images, sous budget', () => {
    const d = res.chargements.filter((c: any) => c.fichier === 'detail.glb' && c.noeud === 'canyon');
    expect(d.length).toBeGreaterThan(0);
    for (const c of d) {
      expect(c.images).toBeGreaterThan(3);
      // budget par image : 6 Mo ; un seul morceau peut le dépasser, jamais de beaucoup
      expect(c.octetsGpu / c.images).toBeLessThan(6 * 2 ** 20);
    }
  });

  it('libère la mémoire en quittant une région : pas de fuite après A → B → A', () => {
    const fin = res.memoireFin.parNoeud;
    // revenu en forêt : le détail du canyon a été libéré, il ne reste que son lointain
    expect(res.evenements.some((e: any) => e.type === 'detail-libere' && e.noeud === 'canyon')).toBe(true);
    expect(fin.canyon ?? 0).toBeLessThan(2 ** 20);
    // géométries vivantes et mémoire GPU reviennent au niveau d'avant le préchargement de B
    // (même ensemble chargé : détail de A, de la marche et de la terra, lointains)
    const avantB = premier('worker-demarre', 'canyon').temps;
    const ref = res.bilan.serie.filter((x: any) => x.t < avantB - 0.5).at(-1);
    const c = res.bilan.charge;
    const derniere = res.bilan.serie.at(-1);
    console.log(`[mémoire] avant B : ${ref.geometries} géométries, ${ref.gpuMo.toFixed(1)} Mo · pic ${c.geometriesMax}, ${c.gpuMoMax.toFixed(1)} Mo · fin : ${derniere.geometries}, ${derniere.gpuMo.toFixed(1)} Mo`);
    expect(derniere.geometries).toBeLessThanOrEqual(ref.geometries + 2);
    expect(derniere.gpuMo).toBeLessThanOrEqual(ref.gpuMo + 0.5);
    expect(c.gpuMoMax).toBeGreaterThan(ref.gpuMo + 8);
  });
});

describe('rejeu déterministe', () => {
  /** Rejoue une session ; vérifie au passage que chaque état restauré est bien celui produit avant la suspension. */
  async function rejouer(region: string, messages: MessageVersRegion[]) {
    const url = pathToFileURL(resolve(RACINE, `dist/monde/noeuds/${region}/comportement.js`)).href;
    const mod = await import(`${url}?r=${Math.random()}`);
    let ex = creerExecuteur(mod.default);
    const etats: string[] = [];
    let chaineRompue = false;
    for (const m of messages) {
      if (m.t === 'init') {
        ex = creerExecuteur(mod.default); // nouveau Worker après une suspension
        if (m.etat !== null && empreinteEtat(m.etat) !== etats.at(-1)) chaineRompue = true;
      }
      for (const s of ex.traiter(m)) {
        if (s.t === 'erreur') throw new Error(`${region} : ${s.message}`);
        if (s.t === 'etat') etats.push(s.empreinte);
      }
    }
    return { etats, finale: etats.at(-1), chaineRompue };
  }

  it('redonne, pour chaque région, l’empreinte d’état du navigateur', async () => {
    for (const [region, messages] of Object.entries(res.journaux) as [string, MessageVersRegion[]][]) {
      expect(messages.at(-1)!.t).toBe('suspendre');
      const a = await rejouer(region, messages);
      const b = await rejouer(region, messages);
      expect(a.chaineRompue).toBe(false);
      expect(a.etats).toEqual(b.etats);
      expect(a.finale).toBe(res.empreintes[region]);
      console.log(`[rejeu] ${region} : ${messages.length} messages, ${a.etats.length} suspension(s) → ${a.finale}`);
    }
  });

  it('diverge si une entrée change (l’empreinte dépend bien des entrées)', async () => {
    const messages = structuredClone(res.journaux.foret) as MessageVersRegion[];
    const i = messages.findIndex((m: any) => m.t === 'tick' && m.entrees.actions.length);
    expect(i).toBeGreaterThan(0);
    (messages[i] as any).entrees.actions = [];
    const r = await rejouer('foret', messages);
    expect(r.chaineRompue || r.finale !== res.empreintes.foret).toBe(true);
  });
});
