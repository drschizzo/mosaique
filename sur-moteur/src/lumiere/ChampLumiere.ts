/**
 * La lumière est un champ spatial géré par le sur-moteur : un dôme global dont
 * les paramètres dépendent de l'heure, elle-même fonction de la position du
 * visiteur (heure du monde, heure imposée par une région, glissement dans une marche).
 */

export type RVB = [number, number, number];

export interface Lumiere {
  heure: number;
  /** Azimut du soleil dans le repère racine (radians, angle de atan2(x, z)). */
  azimut: number;
  elevation: number;
  soleil: RVB;
  intensiteSoleil: number;
  ciel: RVB;
  sol: RVB;
  intensiteAmbiante: number;
  zenith: RVB;
  horizon: RVB;
  brouillard: RVB;
  densiteBrouillard: number;
  exposition: number;
  etoiles: number;
}

interface Cle {
  h: number;
  soleil: RVB;
  i: number;
  ciel: RVB;
  sol: RVB;
  amb: number;
  zenith: RVB;
  horizon: RVB;
  brouillard: RVB;
  expo: number;
  etoiles: number;
}

const hex = (s: string): RVB => [parseInt(s.slice(1, 3), 16) / 255, parseInt(s.slice(3, 5), 16) / 255, parseInt(s.slice(5, 7), 16) / 255];

// Couleurs sRGB ; le rendu les convertit.
const CLES: Cle[] = [
  { h: 0, soleil: hex('#6070a0'), i: 0.0, ciel: hex('#1a2440'), sol: hex('#0c0f18'), amb: 0.35, zenith: hex('#05070f'), horizon: hex('#141c33'), brouillard: hex('#121a2c'), expo: 1.2, etoiles: 1 },
  { h: 5.0, soleil: hex('#6070a0'), i: 0.0, ciel: hex('#24304f'), sol: hex('#10131c'), amb: 0.4, zenith: hex('#0a0f22'), horizon: hex('#2b3553'), brouillard: hex('#232c45'), expo: 1.15, etoiles: 0.8 },
  { h: 6.3, soleil: hex('#ff9a5c'), i: 0.9, ciel: hex('#8a8fb8'), sol: hex('#4a3a3a'), amb: 0.55, zenith: hex('#3c5a8f'), horizon: hex('#f0a878'), brouillard: hex('#c9a08e'), expo: 1.05, etoiles: 0.1 },
  { h: 8.5, soleil: hex('#ffe2b8'), i: 2.4, ciel: hex('#a9c6ea'), sol: hex('#5b5444'), amb: 0.75, zenith: hex('#4d86c9'), horizon: hex('#c6dcef'), brouillard: hex('#c4d6e6'), expo: 1.0, etoiles: 0 },
  { h: 13, soleil: hex('#fff4e0'), i: 3.0, ciel: hex('#b4d2f2'), sol: hex('#5e5a48'), amb: 0.8, zenith: hex('#3f7fcf'), horizon: hex('#cfe3f4'), brouillard: hex('#c8dbea'), expo: 1.0, etoiles: 0 },
  { h: 17, soleil: hex('#ffd9a0'), i: 2.6, ciel: hex('#b0c4e0'), sol: hex('#635646'), amb: 0.72, zenith: hex('#4a7cc0'), horizon: hex('#e8d8c0'), brouillard: hex('#d6cfc4'), expo: 1.0, etoiles: 0 },
  { h: 19.2, soleil: hex('#ffb070'), i: 1.9, ciel: hex('#b4a2c0'), sol: hex('#6a5048'), amb: 0.72, zenith: hex('#3d4f8a'), horizon: hex('#ffb070'), brouillard: hex('#d9a888'), expo: 1.05, etoiles: 0 },
  { h: 20.1, soleil: hex('#ff9a62'), i: 1.25, ciel: hex('#9c8cbc'), sol: hex('#6a4c46'), amb: 0.78, zenith: hex('#28336e'), horizon: hex('#ff9a5c'), brouillard: hex('#b88472'), expo: 1.12, etoiles: 0.18 },
  { h: 21.3, soleil: hex('#a05060'), i: 0.15, ciel: hex('#383d68'), sol: hex('#1a1520'), amb: 0.42, zenith: hex('#0e1230'), horizon: hex('#4a3050'), brouillard: hex('#30283e'), expo: 1.15, etoiles: 0.7 },
  { h: 24, soleil: hex('#6070a0'), i: 0.0, ciel: hex('#1a2440'), sol: hex('#0c0f18'), amb: 0.35, zenith: hex('#05070f'), horizon: hex('#141c33'), brouillard: hex('#121a2c'), expo: 1.2, etoiles: 1 },
];

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const lerp3 = (a: RVB, b: RVB, t: number): RVB => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];

/** Élévation du soleil (radians) : jour d'été, lever 5 h 30, coucher 20 h 30. */
export function elevationSoleil(h: number): number {
  const max = (62 * Math.PI) / 180;
  const x = ((h % 24) + 24) % 24;
  const t = (x - 5.5) / 15;
  if (t >= 0 && t <= 1) return Math.sin(Math.PI * t) * max;
  // nuit (9 h) : le soleil passe sous l'horizon et revient, sans saut à minuit
  const u = (((x - 20.5) % 24) + 24) % 24 / 9;
  return -Math.sin(Math.PI * u) * max * 0.35;
}

export function lumierePourHeure(heure: number, azimut: number, brume = 0): Lumiere {
  const h = ((heure % 24) + 24) % 24;
  let i = 0;
  while (i < CLES.length - 2 && CLES[i + 1].h <= h) i++;
  const a = CLES[i];
  const b = CLES[i + 1];
  const t = (h - a.h) / (b.h - a.h);
  const brouillard = lerp3(a.brouillard, b.brouillard, t);
  return {
    heure: h,
    azimut,
    elevation: elevationSoleil(h),
    soleil: lerp3(a.soleil, b.soleil, t),
    intensiteSoleil: lerp(a.i, b.i, t),
    ciel: lerp3(a.ciel, b.ciel, t),
    sol: lerp3(a.sol, b.sol, t),
    intensiteAmbiante: lerp(a.amb, b.amb, t),
    zenith: lerp3(a.zenith, b.zenith, t),
    horizon: lerp3(a.horizon, b.horizon, t),
    brouillard,
    densiteBrouillard: 0.0035 + brume * brume * 0.06,
    exposition: lerp(a.expo, b.expo, t),
    etoiles: lerp(a.etoiles, b.etoiles, t),
  };
}

/** Plus court chemin angulaire. */
export function lerpAngle(a: number, b: number, t: number): number {
  let d = (b - a) % (2 * Math.PI);
  if (d > Math.PI) d -= 2 * Math.PI;
  if (d < -Math.PI) d += 2 * Math.PI;
  return a + d * t;
}

/** Heure interpolée par le plus court chemin sur le cadran. */
export function lerpHeure(a: number, b: number, t: number): number {
  let d = b - a;
  if (d > 12) d -= 24;
  if (d < -12) d += 24;
  return (((a + d * t) % 24) + 24) % 24;
}

export function adoucir(t: number): number {
  const x = Math.min(Math.max(t, 0), 1);
  return x * x * (3 - 2 * x);
}
