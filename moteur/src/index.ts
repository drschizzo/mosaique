/**
 * Moteur 0.1.0 — côté comportement.
 *
 * Une région exporte par défaut le résultat de definirRegion(). Le code tourne
 * dans un Worker sans DOM, sans réseau, sans horloge ni Math.random : le temps
 * vient du tick, le hasard de ctx.alea().
 */
import type { ContexteRegion, DefinitionRegion } from '@mosaique/protocole';
export type { ContexteRegion, DefinitionRegion, Entrees, VueVisiteur, Vec3, Animation } from '@mosaique/protocole';

export const VERSION_MOTEUR = '0.1.0';

export function definirRegion<E>(def: DefinitionRegion<E>): DefinitionRegion<E> {
  return def;
}

/** Distance horizontale entre deux points. */
export function distanceH(a: readonly number[], b: readonly number[]): number {
  return Math.hypot(a[0] - b[0], a[2] - b[2]);
}

/** Allumage progressif d'une liste d'instances émissives, l'une après l'autre. */
export function allumerEnSequence(ctx: ContexteRegion, cibles: string[], intensite: number, intervalle: number, duree = 1.2) {
  cibles.forEach((cible, i) => {
    ctx.animer(cible, {
      type: 'cles',
      propriete: 'emission',
      retard: i * intervalle,
      interpolation: 'douce',
      cles: [
        [0, 0],
        [duree * 0.4, intensite * 1.4],
        [duree, intensite],
      ],
    });
  });
}
