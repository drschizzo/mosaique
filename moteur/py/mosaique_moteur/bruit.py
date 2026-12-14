"""Bruit de gradient 2D déterministe (entiers 32 bits, gradients tabulés)."""
import numpy as np

# 16 directions unitaires tabulées (pas de sin/cos à l'exécution).
_G = np.array(
    [
        (1.0, 0.0), (0.9238795, 0.3826834), (0.7071068, 0.7071068), (0.3826834, 0.9238795),
        (0.0, 1.0), (-0.3826834, 0.9238795), (-0.7071068, 0.7071068), (-0.9238795, 0.3826834),
        (-1.0, 0.0), (-0.9238795, -0.3826834), (-0.7071068, -0.7071068), (-0.3826834, -0.9238795),
        (0.0, -1.0), (0.3826834, -0.9238795), (0.7071068, -0.7071068), (0.9238795, -0.3826834),
    ],
    dtype=np.float64,
)


def _hash(ix, iz, graine):
    with np.errstate(over="ignore"):
        h = (ix.astype(np.int64) * 374761393 + iz.astype(np.int64) * 668265263 + (graine & 0x7FFFFFFF) * 2246822519) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        h = h ^ (h >> 16)
    return h


def bruit2(x, z, graine: int = 0):
    """Bruit de gradient dans [-1, 1] environ, aux points (x, z) (tableaux numpy)."""
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    x0 = np.floor(x)
    z0 = np.floor(z)
    fx = x - x0
    fz = z - z0
    ix = x0.astype(np.int64)
    iz = z0.astype(np.int64)

    def coin(dx, dz):
        g = _G[_hash(ix + dx, iz + dz, graine) & 15]
        return g[..., 0] * (fx - dx) + g[..., 1] * (fz - dz)

    ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    uz = fz * fz * fz * (fz * (fz * 6 - 15) + 10)
    a = coin(0, 0) + ux * (coin(1, 0) - coin(0, 0))
    b = coin(0, 1) + ux * (coin(1, 1) - coin(0, 1))
    return (a + uz * (b - a)) * 1.4142


def fbm2(x, z, graine: int = 0, octaves: int = 4, echelle: float = 1.0, persistance: float = 0.5, lacunarite: float = 2.0):
    """Somme de bruits (fractal Brownian motion), normalisée dans [-1, 1] environ."""
    total = np.zeros(np.broadcast(np.asarray(x), np.asarray(z)).shape)
    amp, freq, norme = 1.0, 1.0 / echelle, 0.0
    for o in range(octaves):
        total += amp * bruit2(np.asarray(x) * freq, np.asarray(z) * freq, graine + o * 1013)
        norme += amp
        amp *= persistance
        freq *= lacunarite
    return total / norme
