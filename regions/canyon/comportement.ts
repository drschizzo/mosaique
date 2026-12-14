/**
 * Région B — canyon du couchant. Écoute cloche.sonnee (émis ailleurs, par une
 * région qu'elle ne connaît pas) et allume ses balises. Rien d'autre n'est partagé.
 */
import { allumerEnSequence, definirRegion } from '@mosaique/moteur';

interface Etat {
  allumees: boolean;
  allumeesA: number;
  cloches: number;
  visites: number;
  vacillements: number;
}

const INTENSITE = 3.2;

function balises(n: number): string[] {
  return Array.from({ length: n }, (_, i) => `Balises/Balise_${String(i + 1).padStart(2, '0')}`);
}

export default definirRegion<Etat>({
  etatInitial: () => ({ allumees: false, allumeesA: -1, cloches: 0, visites: 0, vacillements: 0 }),

  /** À chaque démarrage du Worker, l'état est rejoué sous forme de commandes. */
  demarrer(etat, ctx) {
    if (etat.allumees) for (const b of balises(Number(ctx.manifeste.parametres?.balises ?? 8))) ctx.definir(b, 'emission', INTENSITE);
  },

  entree(etat) {
    etat.visites += 1;
  },

  evenement(etat, nom, _donnees, ctx) {
    if (nom !== 'cloche.sonnee') return;
    etat.cloches += 1;
    if (etat.allumees) return;
    etat.allumees = true;
    etat.allumeesA = ctx.temps;
    allumerEnSequence(ctx, balises(Number(ctx.manifeste.parametres?.balises ?? 8)), INTENSITE, 0.7);
    ctx.ecrire('canyon.balises.allumees', true);
    ctx.journal('une cloche lointaine : les balises s’allument');
  },

  tick(etat, _dt, _entrees, ctx) {
    // les feux vacillent un peu (hasard seedé : rejouable)
    if (!etat.allumees || ctx.temps - etat.allumeesA < 8 || ctx.tick % 9 !== 0) return;
    const liste = balises(Number(ctx.manifeste.parametres?.balises ?? 8));
    const b = liste[Math.floor(ctx.alea() * liste.length)];
    const creux = INTENSITE * (0.55 + 0.3 * ctx.alea());
    etat.vacillements += 1;
    ctx.animer(b, { type: 'cles', propriete: 'emission', interpolation: 'douce', cles: [[0, INTENSITE], [0.12, creux], [0.45, INTENSITE]] });
  },
});
