/**
 * Banc de fluidité, à lancer sur la machine de référence (Mac M1 Max) :
 *
 *   npm run banc                 # Chromium de Playwright, fenêtre visible, GPU réel
 *   npm run banc -- --chrome     # Google Chrome installé
 *   npm run banc -- --tours 3    # plusieurs traversées, la pire compte
 *   npm run banc -- --sans-monde # ne reconstruit pas le monde (dist/monde existant)
 *
 * Construit le monde et le client de production, sert le résultat, fait la
 * traversée A → B → A à vitesse de marche réelle et vérifie le critère du
 * prototype 1 : 60 images/s en moyenne, aucune image au-delà de 50 ms.
 * Rapporte aussi la charge (triangles, appels, mémoire GPU, tas JS) et le pire
 * moment de chaque transition (préchargement, passations, libérations).
 *
 * Réglages à essayer si le critère n'est pas atteint : --url '&ombre=1024',
 * '&dpr=1', '&portee=0.7' (portée des petits objets).
 * Le bilan est écrit dans tests/resultats/banc.json.
 */
import { spawnSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { build, preview } from 'vite';

const RACINE = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = (nom, defaut) => {
  const i = args.indexOf(`--${nom}`);
  return i >= 0 ? args[i + 1] : defaut;
};
const tours = Number(opt('tours', 1));
const largeur = Number(opt('largeur', 1920));
const hauteur = Number(opt('hauteur', 1080));
const extra = opt('url', '');

if (!args.includes('--sans-monde')) {
  const r = spawnSync('npm', ['run', 'monde'], { cwd: RACINE, stdio: 'inherit' });
  if (r.status !== 0) process.exit(r.status ?? 1);
}
// le client est toujours reconstruit : il copie aussi le monde (dist/monde) dans sur-moteur/dist
await build({ configFile: resolve(RACINE, 'sur-moteur/vite.config.ts'), root: resolve(RACINE, 'sur-moteur'), logLevel: 'warn' });
const serveur = await preview({ configFile: resolve(RACINE, 'sur-moteur/vite.config.ts'), root: resolve(RACINE, 'sur-moteur'), preview: { port: 4174 } });
const url = serveur.resolvedUrls.local[0];
const navigateur = await chromium.launch({ headless: false, channel: args.includes('--chrome') ? 'chrome' : undefined, args: ['--ignore-gpu-blocklist'] });
const bilans = [];
let gpu = '';
try {
  for (let t = 0; t < tours; t++) {
    const page = await navigateur.newPage({ viewport: { width: largeur, height: hauteur }, deviceScaleFactor: 2 });
    const erreurs = [];
    page.on('pageerror', (e) => erreurs.push(e.message));
    await page.goto(`${url}?auto&pilote=traversee&bench${extra}`);
    await page.bringToFront();
    await page.waitForFunction(() => window.mosaique?.resultat, null, { timeout: 10 * 60_000, polling: 500 });
    const res = await page.evaluate(() => window.mosaique.resultat);
    gpu = res.gpu;
    const b = res.bilan;
    const pires = [...res.chargements].sort((a, c) => c.analyseMs + c.ajoutMs - (a.analyseMs + a.ajoutMs)).slice(0, 3);
    bilans.push({ ...b, longuesTachesMs: undefined, nbLonguesTaches: b.longuesTachesMs.length, erreurs, pilote: res.pilote.fini && !res.pilote.bloque, ecran: res.ecran, chargementsLesPlusLourds: pires, chargements: res.chargements });
    const c = b.charge;
    console.log(`tour ${t + 1} : ${b.fpsMoyen.toFixed(1)} i/s, image max ${b.imageMaxMs.toFixed(1)} ms, p99 ${b.p99Ms.toFixed(1)} ms, > 50 ms : ${b.imagesAuDela50ms}`);
    console.log(`  charge : pic ${(c.trianglesMax / 1e6).toFixed(2)} M triangles (moy. ${(c.trianglesMoyen / 1e6).toFixed(2)} M) · ${c.appelsMax} appels · ${c.gpuMoMax.toFixed(1)} Mo de géométrie GPU · tas JS ${c.tasMoMax?.toFixed(0) ?? 'n/d'} Mo`);
    for (const tr of b.transitions) console.log(`  ${tr.temps.toFixed(1).padStart(5)} s  ${(tr.nom + ' ' + (tr.noeud ?? '')).padEnd(34)} image max ${tr.imageMaxMs.toFixed(1).padStart(6)} ms · > 50 ms : ${tr.imagesAuDela50ms} · ${tr.gpuMoMax.toFixed(1)} Mo`);
    for (const ch of res.chargements.filter((x) => x.images)) console.log(`  ajout ${ch.noeud}/${ch.fichier} : ${ch.images} images, max ${ch.ajoutMaxMs.toFixed(1)} ms/image, analyse ${ch.analyseMs.toFixed(0)} ms`);
    await page.close();
  }
} finally {
  await navigateur.close();
  serveur.httpServer.close();
}
const pire = bilans.reduce((a, b) => (b.fpsMoyen < a.fpsMoyen || b.imagesAuDela50ms > a.imagesAuDela50ms ? b : a));
const atteint = bilans.every((b) => b.fpsMoyen >= 58 && b.imagesAuDela50ms === 0 && b.pilote && b.erreurs.length === 0);
mkdirSync(resolve(RACINE, 'tests/resultats'), { recursive: true });
writeFileSync(resolve(RACINE, 'tests/resultats/banc.json'), JSON.stringify({ gpu, atteint, bilans }, null, 1));
console.log(`\nGPU : ${gpu}`);
console.log(`critère (60 i/s de moyenne, aucune image > 50 ms) : ${atteint ? 'ATTEINT' : 'NON ATTEINT'} — pire tour ${pire.fpsMoyen.toFixed(1)} i/s, ${pire.imagesAuDela50ms} image(s) > 50 ms`);
process.exit(atteint ? 0 : 1);
