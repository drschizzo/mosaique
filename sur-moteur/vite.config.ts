import { defineConfig } from 'vite';
import { resolve } from 'node:path';

// Le monde construit (dist/monde à la racine du dépôt) est servi tel quel sous /monde/.
export default defineConfig({
  publicDir: resolve(__dirname, '../dist'),
  base: './',
  server: { port: 5173, host: true },
  preview: { port: 4173, host: true },
  worker: { format: 'es' },
  build: { target: 'es2022', outDir: 'dist', emptyOutDir: true, chunkSizeWarningLimit: 1200 },
});
