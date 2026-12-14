"""Palettes du moteur. Couleurs données en sRGB, converties en linéaire pour l'export."""
import numpy as np


def hex_vers_srgb(h: str):
    h = h.lstrip("#")
    return np.array([int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)])


def melanger(a, b, t):
    t = np.clip(np.asarray(t, dtype=np.float64), 0.0, 1.0)[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


# Matériaux communs : le host les crée une fois pour toutes (shaders compilés au démarrage).
MATERIAUX = ("sol", "roche", "feuillage", "ecorce", "eau", "pierre", "bois", "metal", "balise", "brume")
