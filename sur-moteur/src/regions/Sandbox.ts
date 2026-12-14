/** Côté host : un Worker par région active, un journal de tout ce qu'on lui envoie (rejeu). */
import type { MessageVersHote, MessageVersRegion } from '@mosaique/protocole';
import type { NoeudMonde } from '../monde/types';

export type EtatSandbox = 'demarrage' | 'active' | 'suspension' | 'arretee' | 'en-erreur';

export interface SortieRegion {
  region: string;
  message: MessageVersHote & { ms?: number };
}

export class SandboxRegion {
  private worker: Worker;
  etat: EtatSandbox = 'demarrage';
  /** Journal propre à ce Worker ; le host en tient aussi un par région, à travers les suspensions. */
  readonly journal: MessageVersRegion[] = [];
  derniereEmpreinte = '';
  erreurs = 0;
  msMax = 0;
  msTotal = 0;
  nbMessages = 0;
  readonly creeA: number;
  private resoudreEtat: ((e: unknown, empreinte: string) => void) | null = null;

  constructor(
    readonly noeud: NoeudMonde,
    urlComportement: string,
    private readonly recevoir: (s: SortieRegion) => void,
    horloge: number,
    private readonly journalRegion: MessageVersRegion[] = [],
  ) {
    this.creeA = horloge;
    this.worker = new Worker(new URL('./bootstrap.ts', import.meta.url), { type: 'module', name: `region:${noeud.id}` });
    this.worker.onmessage = (e) => this.surMessage(e.data);
    this.worker.onerror = (e) => {
      this.etat = 'en-erreur';
      console.error(`[région ${noeud.id}]`, e.message);
    };
    this.worker.postMessage({ t: 'charger', url: urlComportement });
  }

  envoyer(m: MessageVersRegion) {
    if (this.etat === 'arretee' || this.etat === 'en-erreur') return;
    this.journal.push(m);
    this.journalRegion.push(m);
    this.worker.postMessage(m);
  }

  private surMessage(m: MessageVersHote & { ms?: number; t: string }) {
    if ((m as any).t === 'charge') return;
    if (m.t === 'pret') this.etat = 'active';
    if (m.t === 'erreur') {
      this.erreurs++;
      console.warn(`[région ${this.noeud.id}] ${m.message}`);
    }
    if (typeof m.ms === 'number') {
      this.msMax = Math.max(this.msMax, m.ms);
      this.msTotal += m.ms;
      this.nbMessages++;
    }
    if ('empreinte' in m) this.derniereEmpreinte = m.empreinte;
    if (m.t === 'etat' && this.resoudreEtat) {
      this.resoudreEtat(m.etat, m.empreinte);
      this.resoudreEtat = null;
      return;
    }
    this.recevoir({ region: this.noeud.id, message: m });
  }

  /** Demande l'état, puis termine le Worker. */
  suspendre(): Promise<{ etat: unknown; empreinte: string }> {
    this.etat = 'suspension';
    return new Promise((ok) => {
      this.resoudreEtat = (etat, empreinte) => {
        this.worker.terminate();
        this.etat = 'arretee';
        ok({ etat, empreinte });
      };
      this.journal.push({ t: 'suspendre' });
      this.journalRegion.push({ t: 'suspendre' });
      this.worker.postMessage({ t: 'suspendre' });
    });
  }

  arreter() {
    this.worker.terminate();
    this.etat = 'arretee';
  }
}
