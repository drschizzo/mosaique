// Vérifie que l'environnement Python du build existe avant `npm run monde`.
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const python = resolve(dirname(fileURLToPath(import.meta.url)), '..', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
if (!existsSync(python)) {
  console.error(`Environnement Python absent (${python}).
Installez-le une fois, à la racine du dépôt :
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`);
  process.exit(1);
}
