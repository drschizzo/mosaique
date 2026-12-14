/**
 * Capture vidéo de la traversée A → B → A, image par image, à pas fixe.
 *
 *   npm run monde && node outils/capturer-video.mjs [sortie.mp4] [--vitesse 2] [--ips 30] [--largeur 1280 --hauteur 720]
 *
 * Le temps de la simulation n'avance que lorsque le script le demande : la vidéo
 * est fluide quelle que soit la vitesse de rendu de la machine (ici, en logiciel).
 * Nécessite ffmpeg (libx264).
 */
import { spawnSync } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { createServer } from 'vite';

const RACINE = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = (nom, defaut) => {
  const i = args.indexOf(`--${nom}`);
  return i >= 0 ? args[i + 1] : defaut;
};
const sortie = resolve(args.find((a, i) => !a.startsWith('--') && !args[i - 1]?.startsWith('--')) ?? resolve(RACINE, 'docs/media/traversee.mp4'));
const ips = Number(opt('ips', 30));
const vitesse = Number(opt('vitesse', 2));
const largeur = Number(opt('largeur', 1280));
const hauteur = Number(opt('hauteur', 720));
const maxImages = Number(opt('max', 20000));
const images = resolve(RACINE, 'tests/resultats/images');

rmSync(images, { recursive: true, force: true });
mkdirSync(images, { recursive: true });
mkdirSync(dirname(sortie), { recursive: true });

const serveur = await createServer({ configFile: resolve(RACINE, 'sur-moteur/vite.config.ts'), root: resolve(RACINE, 'sur-moteur'), server: { port: 5198 }, logLevel: 'error' });
await serveur.listen();
const navigateur = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
try {
  const page = await navigateur.newPage({ viewport: { width: largeur, height: hauteur } });
  page.on('pageerror', (e) => console.error('[page]', e.message));
  await page.goto(`${serveur.resolvedUrls.local[0]}?auto&pilote=traversee&vitesse=${vitesse}&capture=${ips}&dpr=1`);
  await page.waitForFunction(() => window.mosaique?.pasFixe, null, { timeout: 120_000 });
  await page.waitForTimeout(3000); // lointains et détail de départ
  const t0 = Date.now();
  let n = 0;
  for (; n < maxImages; n++) {
    const fini = await page.evaluate((dt) => {
      const h = window.mosaique;
      h.image(dt);
      return !!h.resultat;
    }, 1 / ips);
    // laisse au navigateur le temps de finir chargements et messages des Workers
    await page.evaluate(() => new Promise((r) => setTimeout(r, 0)));
    await page.screenshot({ path: `${images}/${String(n).padStart(5, '0')}.jpg`, type: 'jpeg', quality: 92 });
    if (n % 150 === 0) console.log(`image ${n} (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
    if (fini) break;
  }
  console.log(`${n + 1} images capturées, encodage…`);
  const r = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(ips), '-i', `${images}/%05d.jpg`, '-c:v', 'libx264', '-preset', 'slow', '-crf', '26', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', sortie], { stdio: 'inherit' });
  if (r.status !== 0) throw new Error('ffmpeg a échoué');
  console.log(`→ ${sortie}`);
} finally {
  await navigateur.close();
  await serveur.close();
}
