/**
 * Région A — forêt tempérée. Comportement seulement : la région ne dessine rien,
 * elle anime des instances déclarées dans scene.usda et émet des événements.
 */
import { definirRegion, distanceH } from '@mosaique/moteur';

interface Etat {
  coups: number;
  dernierCoup: number;
  visites: number;
}

const CLOCHE = 'Portique/Cloche';
const REPOS = 1.5; // secondes entre deux coups

export default definirRegion<Etat>({
  etatInitial: () => ({ coups: 0, dernierCoup: -1000, visites: 0 }),

  entree(etat) {
    etat.visites += 1;
  },

  tick(etat, _dt, entrees, ctx) {
    for (const action of entrees.actions) {
      if (action.type !== 'utiliser' || action.cible !== CLOCHE) continue;
      if (ctx.temps - etat.dernierCoup < REPOS) continue;
      etat.coups += 1;
      etat.dernierCoup = ctx.temps;
      ctx.animer(CLOCHE, { type: 'oscillation', propriete: 'rotation', axe: 0, amplitude: 0.55, frequence: 0.85, amortissement: 0.45 });
      ctx.emettre('cloche.sonnee', { coups: etat.coups });
      ctx.ecrire('foret.cloche.coups', etat.coups);
      ctx.journal(`la cloche sonne (${etat.coups})`);
    }
    // la cloche frémit quand on passe tout près
    const v = entrees.visiteur;
    if (v && ctx.tick % 30 === 0 && distanceH(v.pos, [8, 0, -14]) < 2.2 && ctx.temps - etat.dernierCoup > 4) {
      ctx.animer(CLOCHE, { type: 'oscillation', propriete: 'rotation', axe: 2, amplitude: 0.04, frequence: 1.3, amortissement: 1.2 });
    }
  },
});
