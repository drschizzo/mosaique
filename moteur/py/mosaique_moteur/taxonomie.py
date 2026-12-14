"""Taxonomie commune v0 (noyau) : genres de seuils, sols, végétations.

Le vocabulaire est petit et versionné ; les marches générées s'en servent pour
raccorder deux régions qu'elles ne connaissent que par leurs seuils.
"""
from . import vegetation as veg

VERSION = "0.1"

# Genres compatibles entre eux (relation symétrique).
COMPATIBLES = {
    "sentier": {"sentier", "route", "porte"},
    "route": {"route", "sentier", "porte"},
    "porte": {"porte", "sentier", "route", "couloir"},
    "couloir": {"couloir", "porte"},
    "riviere": {"riviere", "eau"},
    "eau": {"eau", "riviere"},
    "ciel": {"ciel"},
}

SOLS = {
    "herbe": "#6b9440",
    "terre": "#8a6f4e",
    "sable": "#d8b483",
    "roche": "#8a8580",
    "neige": "#eef2f5",
    "gravier": "#9a958a",
    "boue": "#5a4a3a",
}

# nom → (constructeur de prototype, échelle min, max, collision (rayon local) ou None, grand ?)
VEGETATIONS = {
    "conifere": (lambda v: veg.conifere(v), 8.0, 13.0, 0.06, True),
    "feuillu": (lambda v: veg.feuillu(v), 6.0, 9.0, 0.07, True),
    "fougere": (lambda v: veg.fougere(), 1.0, 1.8, None, False),
    "broussaille": (lambda v: veg.buisson(v, "#8c8a55"), 0.8, 1.6, None, False),
    "buisson": (lambda v: veg.buisson(v), 1.0, 2.0, None, False),
    "cactus": (lambda v: veg.cactus(v), 1.6, 2.8, 0.1, False),
    "arbre-nuage": (lambda v: veg.feuillu(v), 6.0, 9.0, 0.07, True),
}


def compatibles(a: str, b: str) -> bool:
    return b in COMPATIBLES.get(a, set())
