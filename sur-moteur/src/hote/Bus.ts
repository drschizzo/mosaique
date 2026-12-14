/**
 * Bus d'événements publics. Une région n'émet que ce qu'elle déclare et ne
 * reçoit que ce qu'elle écoute. Le journal est ordonné ; une région absente
 * reçoit à son démarrage les événements qu'elle a manqués.
 */
export interface EvenementJournal {
  rang: number;
  source: string;
  nom: string;
  donnees: unknown;
  temps: number;
}

export class Bus {
  readonly journal: EvenementJournal[] = [];
  private vus = new Map<string, number>();
  refuses = 0;

  constructor(private readonly declarations: Record<string, { emet: string[]; ecoute: string[] }>) {}

  emettre(source: string, nom: string, donnees: unknown, temps: number): EvenementJournal | null {
    if (!this.declarations[source]?.emet.includes(nom)) {
      this.refuses++;
      return null;
    }
    const e = { rang: this.journal.length, source, nom, donnees, temps };
    this.journal.push(e);
    return e;
  }

  /** Événements que `region` écoute et n'a pas encore reçus ; les marque comme livrés. */
  aLivrer(region: string): EvenementJournal[] {
    const ecoute = this.declarations[region]?.ecoute ?? [];
    const depuis = this.vus.get(region) ?? 0;
    const res = this.journal.slice(depuis).filter((e) => e.source !== region && ecoute.includes(e.nom));
    this.vus.set(region, this.journal.length);
    return res;
  }
}
