import { describe, expect, it } from 'vitest';
import { accoler, appliquer, composer, inverser, type Placement } from '../src/monde/Graphe';
import type { Port } from '../src/monde/types';

const proche = (a: number[], b: number[]) => a.forEach((v, i) => expect(v).toBeCloseTo(b[i], 9));

describe('placement par ports', () => {
  it('fait coïncider les ports, directions opposées', () => {
    const pa: Port = { pos: [-80, 14, 0], dir: [-1, 0, 0], genre: 'sentier', largeur: 4 };
    const pb: Port = { pos: [0, 0, 0], dir: [0, 0, -1], genre: 'sentier', largeur: 4 };
    const pl = accoler(pa, pb);
    proche(appliquer(pl, pb.pos), pa.pos);
    // un point devant pb (vers l'intérieur de B) est derrière pa (hors de A)
    const devantB = appliquer(pl, [0, 0, 10]);
    proche(devantB, [-90, 14, 0]);
  });

  it('compose et inverse', () => {
    const a: Placement = { theta: 0.7, t: [3, 1, -2] };
    const b: Placement = { theta: -1.9, t: [10, 0, 5] };
    const p = [1.5, 2, -4];
    proche(appliquer(composer(a, b), p), appliquer(a, appliquer(b, p)));
    proche(appliquer(inverser(a), appliquer(a, p)), p);
  });
});
