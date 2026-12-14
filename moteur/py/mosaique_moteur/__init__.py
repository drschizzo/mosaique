"""Moteur 0.1.0 — côté génération (build).

Primitives déterministes pour écrire le générateur d'une région : bruit,
terrain en grille, maillages low-poly, végétation, écriture USD. Tout est
calculé en numpy sans fonctions transcendantes dans les boucles chaudes, et
les sorties sont arrondies au millimètre : deux builds identiques produisent
les mêmes fichiers.
"""

VERSION = "0.1.0"

from .alea import alea, graine_de  # noqa: E402,F401
from .bruit import bruit2, fbm2  # noqa: E402,F401
from .terrain import Terrain  # noqa: E402,F401
from .maillage import Maillage  # noqa: E402,F401
from . import formes, couleurs  # noqa: E402,F401
