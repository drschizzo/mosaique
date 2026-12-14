/**
 * Point d'entrée du Worker d'une région (code du host, pas de l'auteur).
 * Retire le réseau, le stockage et les horloges, puis charge le module de la
 * région et lui fait suivre les messages du protocole par l'exécuteur de référence.
 */
import { creerExecuteur, type MessageVersRegion } from '@mosaique/protocole';

const maintenant = performance.now.bind(performance);
const g = self as any;

function neutraliser() {
  const retirer = ['fetch', 'XMLHttpRequest', 'WebSocket', 'WebSocketStream', 'EventSource', 'importScripts', 'indexedDB', 'caches', 'BroadcastChannel', 'Worker', 'SharedWorker', 'WebTransport', 'RTCPeerConnection'];
  for (const nom of retirer) {
    try {
      Object.defineProperty(g, nom, { value: undefined, configurable: false, writable: false });
    } catch {
      /* déjà absent */
    }
  }
  const interdit = (quoi: string) => () => {
    throw new Error(`${quoi} est indisponible dans une région : utiliser ctx.alea() et ctx.temps`);
  };
  Math.random = interdit('Math.random');
  Date.now = interdit('Date.now');
  try {
    Object.defineProperty(performance, 'now', { value: interdit('performance.now') });
  } catch {
    /* */
  }
}

let executeur: ReturnType<typeof creerExecuteur> | null = null;
const enAttente: MessageVersRegion[] = [];

self.onmessage = async (e: MessageEvent) => {
  const m = e.data;
  if (m && m.t === 'charger') {
    neutraliser();
    try {
      const mod = await import(/* @vite-ignore */ m.url);
      executeur = creerExecuteur(mod.default);
      (self as any).postMessage({ t: 'charge' });
      for (const x of enAttente.splice(0)) traiter(x);
    } catch (err) {
      (self as any).postMessage({ t: 'erreur', message: `chargement : ${err instanceof Error ? err.message : String(err)}` });
    }
    return;
  }
  if (!executeur) {
    enAttente.push(m);
    return;
  }
  traiter(m);
};

function traiter(m: MessageVersRegion) {
  const t0 = maintenant();
  const sorties = executeur!.traiter(m);
  const ms = maintenant() - t0;
  for (const s of sorties) (self as any).postMessage({ ...s, ms });
}
