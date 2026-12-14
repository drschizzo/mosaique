"""Végétation et rochers low-poly, et dispersion déterministe."""
from __future__ import annotations

import numpy as np

from . import formes
from .bruit import fbm2
from .couleurs import hex_vers_srgb as c
from .maillage import Maillage


def conifere(variante: int = 0):
    """Tronc + trois cônes empilés. Hauteur ~ 1 (à échelonner)."""
    tr = formes.tronc(0.05, 0.035, 0.25, 5, couleur=c("#6b4a33"))
    etages = []
    for k, (r, h, y) in enumerate([(0.32, 0.42, 0.18), (0.25, 0.36, 0.42), (0.16, 0.3, 0.64)]):
        r *= 1 + 0.08 * ((variante + k) % 3 - 1)
        etages.append(formes.cone(r, h, 7, y0=y, couleur=c("#2f5d3a"), phase=0.4 * k + variante))
    f = Maillage.fusionner(etages)
    # assombrir le bas des étages
    f.couleurs = f.couleurs * (0.75 + 0.35 * np.clip(f.points[:, 1:2] / 0.95, 0, 1))
    return [(tr, "ecorce"), (f, "feuillage")]


def feuillu(variante: int = 0):
    tr = formes.tronc(0.06, 0.04, 0.45, 5, couleur=c("#5e4632"))
    blobs = []
    for k, (dx, dy, dz, r) in enumerate([(0, 0.62, 0, 0.3), (0.14, 0.52, 0.05, 0.2), (-0.12, 0.55, -0.08, 0.22)][: 2 + variante % 2]):
        b = formes.bosseler(formes.icosphere(r, 1), r * 0.18, 4.0, 31 + variante * 7 + k).translater((dx, dy, dz))
        blobs.append(b)
    f = Maillage.fusionner(blobs).teinter(c("#4f7a35"))
    f.couleurs = f.couleurs * (0.7 + 0.45 * np.clip((f.points[:, 1:2] - 0.3) / 0.6, 0, 1))
    return [(tr, "ecorce"), (f, "feuillage")]


def fougere():
    feuilles = [formes.cone(0.42, 0.32, 5, couleur=c("#5d8a3c"), base=False, phase=0.3), formes.cone(0.25, 0.42, 4, couleur=c("#6a9a44"), base=False, phase=1.1)]
    return [(Maillage.fusionner(feuilles), "feuillage")]


def buisson(variante: int = 0, teinte="#6d7f3a"):
    b = formes.bosseler(formes.icosphere(0.5, 0), 0.12, 3.0, 5 + variante).echelonner((1, 0.65, 1)).translater((0, 0.22, 0))
    return [(b.teinter(c(teinte)), "feuillage")]


def rocher(variante: int = 0, teinte="#8a877f"):
    r = formes.bosseler(formes.icosphere(0.5, 1), 0.16, 2.2, 101 + variante * 13).echelonner((1.0, 0.7, 0.85)).translater((0, 0.18, 0))
    m = r.teinter(c(teinte))
    m.couleurs = m.couleurs * (0.8 + 0.3 * np.clip(m.points[:, 1:2] / 0.6, 0, 1))
    return [(m, "roche")]


def cactus(variante: int = 0):
    corps = formes.tronc(0.12, 0.1, 1.0, 6, couleur=c("#5f7d4a"))
    bras = formes.tronc(0.07, 0.06, 0.35, 5, couleur=c("#5f7d4a")).translater((0.17 if variante % 2 else -0.17, 0.45, 0))
    return [(Maillage.fusionner([corps, bras]), "feuillage")]


def disperser(terrain, rng: np.random.Generator, pas: float, densite, exclusion=None, marge_bord: float = 2.0):
    """Grille jittée : un candidat par cellule de `pas`, gardé avec la probabilité densite(x, z) (0..1).

    `exclusion(x, z)` renvoie True là où il ne faut rien poser. Renvoie des positions (x, y, z).
    """
    x0, z0 = terrain.x0 + marge_bord, terrain.z0 + marge_bord
    x1 = terrain.x0 + (terrain.nx - 1) * terrain.pas - marge_bord
    z1 = terrain.z0 + (terrain.nz - 1) * terrain.pas - marge_bord
    gx = np.arange(x0, x1, pas)
    gz = np.arange(z0, z1, pas)
    X, Z = np.meshgrid(gx, gz)
    X = X.ravel() + rng.uniform(0, pas, X.size)
    Z = Z.ravel() + rng.uniform(0, pas, Z.size)
    garde = rng.uniform(0, 1, X.size) < np.clip(densite(X, Z), 0, 1)
    if exclusion is not None:
        garde &= ~exclusion(X, Z)
    X, Z = X[garde], Z[garde]
    X = np.clip(X, x0, x1)
    Z = np.clip(Z, z0, z1)
    return np.stack([X, terrain.hauteur(X, Z), Z], axis=1)


def densite_bruit(graine: int, echelle: float, seuil: float = 0.0, contraste: float = 2.0):
    return lambda x, z: 0.5 + contraste * (fbm2(x, z, graine, 3, echelle) - seuil)
