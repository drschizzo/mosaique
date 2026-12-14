/** Interface minimale : où l'on est, l'heure, la fluidité, l'objet utilisable, les invitations. */
import { Mesures } from '../mesures/Mesures';
import type { Hote } from '../hote/Hote';

const fmtHeure = (h: number) => `${Math.floor(h)} h ${String(Math.floor((h % 1) * 60)).padStart(2, '0')}`;

export class Hud {
  private lieu = document.getElementById('lieu')!;
  private info = document.getElementById('info')!;
  private action = document.getElementById('action')!;
  private message = document.getElementById('message')!;
  private debug = document.getElementById('debug')!;
  private dernierLieu = '';
  private finMessage = 0;
  montrerDebug = new URLSearchParams(location.search).has('debug');

  constructor(private readonly hote: Hote) {
    window.addEventListener('keydown', (e) => {
      if (e.code === 'F3' || e.code === 'Backquote') {
        this.montrerDebug = !this.montrerDebug;
        e.preventDefault();
      }
      // jalon 3 : téléportation brute vers l'autre région (débogage)
      if (e.code === 'KeyT' && this.montrerDebug) {
        const regions = Object.values(hote.monde.noeuds).filter((n) => n.type === 'region').map((n) => n.id);
        hote.teleporter(regions[(regions.indexOf(hote.courant) + 1) % regions.length]);
      }
    });
  }

  annoncer(texte: string, duree = 6) {
    this.message.textContent = texte;
    this.message.classList.add('visible');
    this.finMessage = this.hote.temps + duree;
  }

  mettreAJour() {
    const h = this.hote;
    const def = h.graphe.noeud(h.courant);
    const lieu = def.type === 'region' ? def.nom : def.type === 'marche' ? `Marche · ${def.nom}` : 'Terra incognita';
    if (lieu !== this.dernierLieu) {
      this.dernierLieu = lieu;
      this.lieu.textContent = lieu;
      if (def.type === 'region') this.annoncer(`${def.nom} — ${def.auteurs?.join(', ')} · ${def.licence?.contenu}`, 4);
      if (def.type === 'terra' && def.invitation)
        this.annoncer(`Terra incognita : le seuil « ${def.invitation.seuil} » (${def.invitation.genre}) de ${def.invitation.region} n'est relié à rien. Une invitation à créer la suite.`, 9);
    }
    this.info.textContent = `${fmtHeure(h.lumiere.heure)} · ${h.mesures.fpsAffiche.toFixed(0)} i/s`;
    if (h.interactifProche) {
      this.action.textContent = `E · ${h.interactifProche.i.libelle}`;
      this.action.classList.add('visible');
    } else this.action.classList.remove('visible');
    if (this.finMessage && h.temps > this.finMessage) {
      this.message.classList.remove('visible');
      this.finMessage = 0;
    }
    this.debug.style.display = this.montrerDebug ? 'block' : 'none';
    if (this.montrerDebug) {
      const r = h.rendu.renderer.info;
      const lignes = [
        `nœud ${h.courant} · s=${def.type !== 'region' ? h.progression(h.courant).toFixed(2) : '-'}`,
        `pos ${h.visiteur.x.toFixed(1)} ${h.visiteur.pied.toFixed(1)} ${h.visiteur.z.toFixed(1)} · ${h.visiteur.vitesse.toFixed(1)} m/s`,
        `appels ${r.render.calls} · triangles ${(r.render.triangles / 1e6).toFixed(2)} M · géométries ${r.memory.geometries}`,
        `GPU (géométrie) ${(h.memoireGpu().total / 2 ** 20).toFixed(1)} Mo · tas JS ${Mesures.tas() >= 0 ? (Mesures.tas() / 2 ** 20).toFixed(0) + ' Mo' : 'n/d'} · téléchargé ${(h.chargeur.octetsCharges / 1e6).toFixed(1)} Mo`,
        ...[...h.noeuds.values()].map(
          (n) =>
            `  ${n.def.id.padEnd(22)} sol:${n.etatSol[0]} loin:${n.etatLointain[0]} détail:${n.etatDetail[0]}${n.tuiles && !n.tuiles.complet ? ` ${(n.tuiles.progression * 100).toFixed(0)}%` : ''}${n.detail?.visible ? `* ${n.tuiles?.morceauxVisibles ?? 0}/${n.tuiles?.morceaux.length ?? 0} morceaux` : ''}${n.lointain?.visible ? ' (lointain)' : ''}${n.tuiles ? ` · ${(n.tuiles.octets / 2 ** 20).toFixed(1)} Mo` : ''}`,
        ),
        ...[...h.sandboxes.values()].map((s) => `  worker ${s.noeud.id} ${s.etat} · ${(s.msTotal / Math.max(1, s.nbMessages)).toFixed(2)} ms/msg (max ${s.msMax.toFixed(1)}) · ${s.derniereEmpreinte}`),
        `bus : ${h.bus.journal.map((e) => e.nom).join(', ') || '—'}`,
      ];
      this.debug.textContent = lignes.join('\n');
    }
  }
}
