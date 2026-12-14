import { describe, expect, it } from 'vitest';
import { creerExecuteur, type DefinitionRegion, type MessageVersRegion } from '../src';

const manifeste = { id: 'essai', version: '1.0.0', evenements: { emet: ['essai.ping'], ecoute: ['autre.pong'] }, ecrit: ['essai.*'] };

const def: DefinitionRegion<{ compte: number; tirages: number[]; recu: number }> = {
  etatInitial: () => ({ compte: 0, tirages: [], recu: 0 }),
  tick(e, _dt, entrees, ctx) {
    e.compte += entrees.actions.length;
    if (ctx.tick % 10 === 0) e.tirages.push(Math.floor(ctx.alea() * 1000));
    if (entrees.actions.length) ctx.emettre('essai.ping', { n: ctx.tick });
  },
  evenement(e) {
    e.recu++;
  },
};

function session(): MessageVersRegion[] {
  const m: MessageVersRegion[] = [{ t: 'init', manifeste, etat: null, contexte: { protocole: '0.1', graine: 42, tickHz: 30, lectures: {} } }];
  for (let n = 1; n <= 100; n++) {
    m.push({ t: 'tick', n, dt: 1 / 30, entrees: { actions: n % 17 === 0 ? [{ type: 'utiliser', cible: 'x' }] : [] } });
    if (n === 50) m.push({ t: 'evenement', nom: 'autre.pong', donnees: null, source: 'autre' });
  }
  return m;
}

function rejouer(messages: MessageVersRegion[]) {
  const ex = creerExecuteur(def);
  const sorties = messages.flatMap((m) => ex.traiter(m));
  return { sorties, empreinte: ex.empreinte() };
}

describe('exécuteur de région', () => {
  it('est déterministe : même suite de messages, même empreinte', () => {
    const a = rejouer(session());
    const b = rejouer(session());
    expect(a.empreinte).toBe(b.empreinte);
    expect(JSON.stringify(a.sorties)).toBe(JSON.stringify(b.sorties));
  });

  it('change d’empreinte quand les entrées changent', () => {
    const s = session();
    (s[5] as any).entrees.actions.push({ type: 'utiliser', cible: 'y' });
    expect(rejouer(s).empreinte).not.toBe(rejouer(session()).empreinte);
  });

  it('reprend exactement après suspension (hasard compris)', () => {
    const msgs = session();
    const ex1 = creerExecuteur(def);
    for (const m of msgs.slice(0, 40)) ex1.traiter(m);
    const [etat] = ex1.traiter({ t: 'suspendre' }) as any;
    const ex2 = creerExecuteur(def);
    ex2.traiter({ ...(msgs[0] as any), etat: etat.etat });
    for (const m of msgs.slice(40)) ex2.traiter(m);
    expect(ex2.empreinte()).toBe(rejouer(msgs).empreinte);
  });

  it('refuse un événement non déclaré', () => {
    const ex = creerExecuteur({ etatInitial: () => ({}), tick: (_e, _d, _i, ctx) => ctx.emettre('pas.declare') });
    ex.traiter(session()[0]);
    const [r] = ex.traiter({ t: 'tick', n: 1, dt: 1 / 30, entrees: { actions: [] } });
    expect(r.t).toBe('erreur');
  });

  it('filtre les événements non écoutés', () => {
    const ex = creerExecuteur(def);
    ex.traiter(session()[0]);
    const avant = ex.empreinte();
    ex.traiter({ t: 'evenement', nom: 'inconnu.x', donnees: null, source: 'z' });
    expect(ex.empreinte()).toBe(avant);
  });
});
