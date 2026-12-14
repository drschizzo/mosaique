import { Hote, OPTIONS_DEFAUT } from './hote/Hote';
import type { Monde } from './monde/types';
import { Hud } from './ui/Hud';
import { installerPilote, PiloteScript, scenarioTraversee, scenarioTerra } from './visiteur/Pilote';

const params = new URLSearchParams(location.search);
const base = params.get('monde') ?? './monde/';

async function lancer() {
  const accueil = document.getElementById('accueil')!;
  const statut = document.getElementById('statut')!;
  const canvas = document.getElementById('vue') as HTMLCanvasElement;
  const reponse = await fetch(`${base}monde.json`);
  if (!reponse.ok || !(reponse.headers.get('content-type') ?? '').includes('json')) {
    throw new Error(`monde introuvable (${base}monde.json). Construisez-le avec « npm run monde », puis rechargez la page.`);
  }
  const monde: Monde = await reponse.json();
  if (monde.protocole !== '0.1') throw new Error(`protocole ${monde.protocole} non reconnu`);
  const options = {
    ...OPTIONS_DEFAUT,
    pixelRatio: Number(params.get('dpr') ?? OPTIONS_DEFAUT.pixelRatio),
    ombres: params.get('ombres') !== '0',
    tailleOmbre: Number(params.get('ombre') ?? OPTIONS_DEFAUT.tailleOmbre),
    facteurPortee: Number(params.get('portee') ?? OPTIONS_DEFAUT.facteurPortee),
    budgetTeleversement: Number(params.get('televersement') ?? OPTIONS_DEFAUT.budgetTeleversement / 2 ** 20) * 2 ** 20,
  };
  const hote = new Hote(canvas, monde, base, options);
  (window as any).mosaique = hote;
  (window as any).mosaiquePilote = { PiloteScript, scenarioTraversee, scenarioTerra };
  statut.textContent = 'Préparation de la première région…';
  await hote.demarrer();
  const hud = new Hud(hote);
  const surImage = hote.surImage;
  hote.surImage = (h) => {
    surImage?.(h);
    hud.mettreAJour();
  };
  installerPilote(hote, params);
  statut.textContent = 'Cliquer pour marcher';
  accueil.classList.add('pret');
  const entrer = () => {
    accueil.classList.add('cache');
    hote.clavier.verrouiller();
  };
  accueil.addEventListener('click', entrer);
  canvas.addEventListener('click', () => hote.clavier.verrouiller());
  if (params.has('auto')) accueil.classList.add('cache');
  // ?capture[=30] : le temps n'avance que sur appel de hote.image(1/30) (capture vidéo image par image)
  if (params.has('capture')) hote.pasFixe = 1 / Number(params.get('capture') || 30);
  requestAnimationFrame(hote.boucle);
}

lancer().catch((e) => {
  console.error(e);
  document.getElementById('statut')!.textContent = `Erreur : ${e.message}`;
});
