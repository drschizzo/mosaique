"""Maillage triangulaire avec couleurs par sommet (sRGB)."""
from __future__ import annotations

import numpy as np


class Maillage:
    def __init__(self, points, faces, couleurs=None):
        self.points = np.asarray(points, dtype=np.float64).reshape(-1, 3)
        self.faces = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
        if couleurs is None:
            couleurs = np.ones((len(self.points), 3))
        c = np.asarray(couleurs, dtype=np.float64)
        if c.ndim == 1:
            c = np.tile(c, (len(self.points), 1))
        self.couleurs = c

    @property
    def nb_triangles(self) -> int:
        return len(self.faces)

    def copie(self) -> "Maillage":
        return Maillage(self.points.copy(), self.faces.copy(), self.couleurs.copy())

    def translater(self, t) -> "Maillage":
        m = self.copie()
        m.points += np.asarray(t, dtype=np.float64)
        return m

    def echelonner(self, s) -> "Maillage":
        m = self.copie()
        m.points *= np.asarray(s, dtype=np.float64)
        return m

    def tourner_y(self, angle: float) -> "Maillage":
        c, s = np.cos(angle), np.sin(angle)
        m = self.copie()
        x, z = m.points[:, 0].copy(), m.points[:, 2].copy()
        m.points[:, 0] = c * x + s * z
        m.points[:, 2] = -s * x + c * z
        return m

    def teinter(self, couleur) -> "Maillage":
        m = self.copie()
        m.couleurs = np.tile(np.asarray(couleur, dtype=np.float64), (len(m.points), 1))
        return m

    @staticmethod
    def fusionner(maillages) -> "Maillage":
        maillages = [m for m in maillages if m is not None and len(m.faces)]
        if not maillages:
            return Maillage(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3)))
        pts, fcs, cls, base = [], [], [], 0
        for m in maillages:
            pts.append(m.points)
            fcs.append(m.faces + base)
            cls.append(m.couleurs)
            base += len(m.points)
        return Maillage(np.concatenate(pts), np.concatenate(fcs), np.concatenate(cls))

    def boite_englobante(self):
        return self.points.min(axis=0), self.points.max(axis=0)
