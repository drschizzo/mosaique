import { describe, expect, it } from 'vitest';
import { Bus } from '../src/hote/Bus';
import { adoucir, lerpAngle, lerpHeure, lumierePourHeure, type Lumiere } from '../src/lumiere/ChampLumiere';
import { Sol } from '../src/monde/Sol';
import type { NoeudMonde } from '../src/monde/types';

describe('bus d’événements', () => {
  const decl = { foret: { emet: ['cloche.sonnee'], ecoute: [] }, canyon: { emet: [], ecoute: ['cloche.sonnee'] } };

  it('refuse ce qui n’est pas déclaré', () => {
    const b = new Bus(decl);
    expect(b.emettre('canyon', 'cloche.sonnee', null, 0)).toBeNull();
    expect(b.emettre('foret', 'autre', null, 0)).toBeNull();
    expect(b.refuses).toBe(2);
    expect(b.journal).toHaveLength(0);
  });

  it('livre une fois, dans l’ordre, y compris à une région absente lors de l’émission', () => {
    const b = new Bus(decl);
    b.emettre('foret', 'cloche.sonnee', { coups: 1 }, 1);
    b.emettre('foret', 'cloche.sonnee', { coups: 2 }, 2);
    expect(b.aLivrer('foret')).toHaveLength(0); // n’écoute pas, et ne se reçoit pas
    const l = b.aLivrer('canyon');
    expect(l.map((e) => e.rang)).toEqual([0, 1]);
    expect(b.aLivrer('canyon')).toHaveLength(0);
    b.emettre('foret', 'cloche.sonnee', { coups: 3 }, 3);
    expect(b.aLivrer('canyon').map((e) => (e.donnees as { coups: number }).coups)).toEqual([3]);
  });
});

describe('champ de lumière', () => {
  const champs: (keyof Lumiere)[] = ['intensiteSoleil', 'intensiteAmbiante', 'exposition', 'etoiles', 'elevation', 'densiteBrouillard'];
  const ecartMax = (a: Lumiere, b: Lumiere) => {
    let m = 0;
    for (const k of champs) m = Math.max(m, Math.abs((a[k] as number) - (b[k] as number)));
    for (const k of ['soleil', 'ciel', 'sol', 'zenith', 'horizon', 'brouillard'] as const) for (let i = 0; i < 3; i++) m = Math.max(m, Math.abs(a[k][i] - b[k][i]));
    return m;
  };

  it('est continu en heure sur tout le cadran (minuit compris)', () => {
    const pas = 1 / 120; // 30 s
    let pire = 0;
    for (let h = 0; h < 24; h += pas) pire = Math.max(pire, ecartMax(lumierePourHeure(h, 0), lumierePourHeure(h + pas, 0)));
    expect(pire).toBeLessThan(0.03);
    expect(ecartMax(lumierePourHeure(23.999, 0), lumierePourHeure(0.001, 0))).toBeLessThan(0.01);
  });

  it('interpole heure et azimut par le plus court chemin', () => {
    expect(lerpHeure(23, 1, 0.5)).toBeCloseTo(0, 9);
    expect(lerpHeure(13.5, 20.1, 1)).toBeCloseTo(20.1, 9);
    expect(lerpAngle(3, -3, 0.5)).toBeCloseTo(Math.PI, 1);
    expect(adoucir(-1)).toBe(0);
    expect(adoucir(2)).toBe(1);
    expect(adoucir(0.5)).toBeCloseTo(0.5, 9);
  });

  it('crépuscule du canyon plus sombre que l’après-midi de la forêt', () => {
    const f = lumierePourHeure(13.5, 0);
    const c = lumierePourHeure(20.1, 0);
    expect(c.intensiteSoleil).toBeLessThan(f.intensiteSoleil);
    expect(c.elevation).toBeLessThan(f.elevation);
    expect(c.elevation).toBeGreaterThan(0);
  });
});

describe('sol', () => {
  const noeud = {
    id: 't',
    sol: { dims: [3, 3], origine: [0, 0], pas: 2 },
    zone: [
      [0, 0],
      [4, 0],
      [4, 4],
      [0, 4],
    ],
    obstacles: [[2, 2, 0.5]],
  } as unknown as NoeudMonde;
  // h = x + 10 z (plan) : l’interpolation bilinéaire doit être exacte
  const h = new Float32Array(9).map((_, i) => (i % 3) * 2 + 10 * Math.floor(i / 3) * 2);
  const sol = new Sol(noeud, h);

  it('interpole bilinéairement et borne aux bords', () => {
    expect(sol.hauteur(1, 3)).toBeCloseTo(31, 4);
    expect(sol.hauteur(-5, -5)).toBeCloseTo(0, 4);
    expect(sol.hauteur(100, 0)).toBeCloseTo(4, 3);
  });

  it('teste la zone praticable et repousse hors des obstacles', () => {
    expect(sol.dans(1, 1)).toBe(true);
    expect(sol.dans(5, 1)).toBe(false);
    const [x, z] = sol.repousser(2.2, 2, 0.3);
    expect(Math.hypot(x - 2, z - 2)).toBeGreaterThanOrEqual(0.8 - 1e-9);
  });

  it('refuse une grille de la mauvaise taille', () => {
    expect(() => new Sol(noeud, new Float32Array(4))).toThrow();
  });
});
