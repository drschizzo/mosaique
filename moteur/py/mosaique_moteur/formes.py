"""Formes low-poly : la direction artistique imposée du moteur 0.1 (facettes, couleurs unies)."""
from __future__ import annotations

import numpy as np

from .bruit import bruit2
from .maillage import Maillage


def _anneau(rayon, y, cotes, phase=0.0):
    a = np.arange(cotes) * (2 * np.pi / cotes) + phase
    return np.stack([np.cos(a) * rayon, np.full(cotes, y), np.sin(a) * rayon], axis=1)


def cone(rayon: float, hauteur: float, cotes: int = 7, y0: float = 0.0, couleur=(1, 1, 1), base=True, phase=0.0) -> Maillage:
    pts = np.concatenate([_anneau(rayon, y0, cotes, phase), [[0, y0 + hauteur, 0]], [[0, y0, 0]]])
    sommet, centre = cotes, cotes + 1
    faces = [[i, sommet, (i + 1) % cotes] for i in range(cotes)]
    if base:
        faces += [[(i + 1) % cotes, centre, i] for i in range(cotes)]
    return Maillage(pts, faces, couleur)


def tronc(r_bas: float, r_haut: float, hauteur: float, cotes: int = 6, y0: float = 0.0, couleur=(1, 1, 1)) -> Maillage:
    pts = np.concatenate([_anneau(r_bas, y0, cotes), _anneau(r_haut, y0 + hauteur, cotes), [[0, y0 + hauteur, 0]]])
    faces = []
    for i in range(cotes):
        j = (i + 1) % cotes
        faces += [[i, cotes + i, j], [j, cotes + i, cotes + j], [cotes + i, 2 * cotes, cotes + j]]
    return Maillage(pts, faces, couleur)


def boite(sx: float, sy: float, sz: float, centre=(0, 0, 0), couleur=(1, 1, 1)) -> Maillage:
    x, y, z = sx / 2, sy / 2, sz / 2
    pts = np.array([[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z], [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]]) + np.asarray(centre)
    faces = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [3, 6, 2], [3, 7, 6], [0, 4, 7], [0, 7, 3], [1, 2, 6], [1, 6, 5]]
    return Maillage(pts, faces, couleur)


_PHI = (1 + 5**0.5) / 2
_ICO_P = np.array(
    [[-1, _PHI, 0], [1, _PHI, 0], [-1, -_PHI, 0], [1, -_PHI, 0], [0, -1, _PHI], [0, 1, _PHI], [0, -1, -_PHI], [0, 1, -_PHI], [_PHI, 0, -1], [_PHI, 0, 1], [-_PHI, 0, -1], [-_PHI, 0, 1]],
    dtype=np.float64,
)
_ICO_F = np.array(
    [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
     [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
)


def icosphere(rayon: float = 1.0, subdivisions: int = 0, couleur=(1, 1, 1)) -> Maillage:
    pts = [p / np.linalg.norm(p) for p in _ICO_P]
    faces = [tuple(f) for f in _ICO_F]
    for _ in range(subdivisions):
        cache, nf = {}, []

        def milieu(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                m = pts[a] + pts[b]
                pts.append(m / np.linalg.norm(m))
                cache[k] = len(pts) - 1
            return cache[k]

        for a, b, c in faces:
            ab, bc, ca = milieu(a, b), milieu(b, c), milieu(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = nf
    return Maillage(np.array(pts) * rayon, faces, couleur)


def bosseler(m: Maillage, amplitude: float, frequence: float, graine: int) -> Maillage:
    """Déforme radialement un maillage par du bruit (rochers, feuillages)."""
    r = m.copie()
    n = bruit2(r.points[:, 0] * frequence + 17.3, r.points[:, 2] * frequence + r.points[:, 1] * frequence * 0.7, graine)
    centre = r.points.mean(axis=0)
    d = r.points - centre
    norme = np.linalg.norm(d, axis=1, keepdims=True)
    norme[norme == 0] = 1
    r.points = r.points + d / norme * (n[:, None] * amplitude)
    return r


def ruban(centre_ligne, largeur: float, y_decalage: float = 0.0, couleur=(1, 1, 1)) -> Maillage:
    """Bande horizontale le long d'une polyligne (x, y, z) : eau, chemins."""
    c = np.asarray(centre_ligne, dtype=np.float64)
    t = np.gradient(c[:, [0, 2]], axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.stack([-t[:, 1], t[:, 0]], axis=1) * (largeur / 2)
    g = c.copy()
    d = c.copy()
    g[:, 0] += n[:, 0]
    g[:, 2] += n[:, 1]
    d[:, 0] -= n[:, 0]
    d[:, 2] -= n[:, 1]
    g[:, 1] += y_decalage
    d[:, 1] += y_decalage
    k = len(c)
    pts = np.empty((2 * k, 3))
    pts[0::2] = g
    pts[1::2] = d
    faces = []
    for i in range(k - 1):
        a, b, cc, dd = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        faces += [[a, b, cc], [b, dd, cc]]
    return Maillage(pts, faces, couleur)
