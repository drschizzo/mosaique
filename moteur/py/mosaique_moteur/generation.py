"""Contexte passé au générateur d'une région : `def generer(g: Generation)`."""
from __future__ import annotations

import numpy as np
from pxr import Usd, UsdGeom

from . import usd as musd
from .alea import alea, graine_de


class Generation:
    def __init__(self, manifeste: dict, scene_auteur: Usd.Stage, sortie: Usd.Stage, racine: str):
        self.manifeste = manifeste
        self.auteur = scene_auteur
        self.stage = sortie
        self.racine = racine
        self.parametres = manifeste.get("parametres", {})
        self.seuils = manifeste["seuils"]
        self.emprise = manifeste["emprise"]["taille"]
        self.graine = graine_de(manifeste["id"], manifeste["version"])

    def alea(self, nom: str) -> np.random.Generator:
        return alea(self.manifeste["id"], self.manifeste["version"], nom)

    def chemin(self, relatif: str) -> str:
        return f"{self.racine}/{relatif}"

    def zones_aplanies(self):
        """Prims de l'auteur marqués `mosaique:aplanir:rayon` : (x, y, z, rayon). Le terrain s'y plie."""
        res = []
        cache = UsdGeom.XformCache()
        for p in self.auteur.Traverse():
            a = p.GetAttribute("mosaique:aplanir:rayon")
            if a and a.HasAuthoredValue():
                t = cache.GetLocalToWorldTransform(p).ExtractTranslation()
                res.append((float(t[0]), float(t[1]), float(t[2]), float(a.Get())))
        return res

    def seuil(self, ident: str) -> dict:
        return next(s for s in self.seuils if s["id"] == ident)

    # raccourcis d'écriture
    def terrain(self, nom, t, couleurs, **kw):
        return musd.ecrire_terrain(self.stage, self.chemin(nom), t, couleurs, **kw)

    def maillage(self, nom, m, materiau, **kw):
        return musd.ecrire_maillage(self.stage, self.chemin(nom), m, materiau, **kw)

    def prototype(self, nom, parties, **kw):
        musd.ecrire_prototype(self.stage, self.chemin(nom), parties, **kw)
        return self.chemin(nom)

    def instancier(self, nom, prototypes, *a, **kw):
        return musd.ecrire_instancier(self.stage, self.chemin(nom), prototypes, *a, **kw)

    def courbe(self, nom, points, role="chemin"):
        return musd.ecrire_chemin(self.stage, self.chemin(nom), points, role)

    def obstacles(self, nom, positions_xz, rayons):
        return musd.ecrire_obstacles(self.stage, self.chemin(nom), positions_xz, rayons)
