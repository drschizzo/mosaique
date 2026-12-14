/** Générateur pseudo-aléatoire seedé (mulberry32), identique sur toutes les plateformes. */
export function creerAlea(graine: number): { suivant(): number; etat(): number; restaurer(e: number): void } {
  let a = graine >>> 0;
  return {
    suivant() {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    },
    etat: () => a,
    restaurer(e: number) {
      a = e >>> 0;
    },
  };
}
