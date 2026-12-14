import { defineConfig } from 'vitest/config';
export default defineConfig({ test: { include: ['protocole/test/**/*.test.ts', 'moteur/test/**/*.test.ts', 'sur-moteur/test/**/*.test.ts'] } });
