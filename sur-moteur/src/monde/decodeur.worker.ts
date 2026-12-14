/**
 * Worker de décodage : télécharge un glb, le décode (décodeur Mosaïque) et renvoie
 * la description et les tampons par transfert. Le fil de rendu ne voit jamais le JSON
 * ni le calcul des matrices d'instances.
 */
import { decoderGlb, transferables } from './glbMosaique';

interface Demande {
  id: number;
  url: string;
}

self.addEventListener('message', async (e: MessageEvent<Demande>) => {
  const { id, url } = e.data;
  try {
    const t0 = performance.now();
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url} : HTTP ${r.status}`);
    const fichier = await r.arrayBuffer();
    const t1 = performance.now();
    const desc = decoderGlb(fichier);
    const t2 = performance.now();
    (self as unknown as Worker).postMessage({ id, desc, fichier, octets: fichier.byteLength, telechargementMs: t1 - t0, decodageMs: t2 - t1 }, transferables(desc, fichier));
  } catch (err) {
    (self as unknown as Worker).postMessage({ id, erreur: (err as Error).message });
  }
});
