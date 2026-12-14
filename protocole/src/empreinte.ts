/** JSON canonique : clés triées, pas d'espaces. Les nombres non finis sont refusés. */
export function jsonCanonique(v: unknown): string {
  if (v === null || typeof v === 'boolean' || typeof v === 'string') return JSON.stringify(v);
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) throw new Error('nombre non fini dans un état');
    return JSON.stringify(v);
  }
  if (Array.isArray(v)) return '[' + v.map(jsonCanonique).join(',') + ']';
  if (typeof v === 'object') {
    const o = v as Record<string, unknown>;
    return (
      '{' +
      Object.keys(o)
        .filter((k) => o[k] !== undefined)
        .sort()
        .map((k) => JSON.stringify(k) + ':' + jsonCanonique(o[k]))
        .join(',') +
      '}'
    );
  }
  throw new Error(`valeur non sérialisable : ${typeof v}`);
}

/** Empreinte 64 bits (FNV-1a sur deux moitiés), en hexadécimal. Pas cryptographique : sert au rejeu. */
export function empreinte(texte: string): string {
  let h1 = 0x811c9dc5 | 0;
  let h2 = 0x01000193 ^ 0x5bd1e995;
  for (let i = 0; i < texte.length; i++) {
    const c = texte.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 0x01000193);
    h2 = Math.imul(h2 ^ c, 0x5bd1e995);
    h2 ^= h2 >>> 15;
  }
  return (h1 >>> 0).toString(16).padStart(8, '0') + (h2 >>> 0).toString(16).padStart(8, '0');
}

export function empreinteEtat(etat: unknown): string {
  return empreinte(jsonCanonique(etat));
}
