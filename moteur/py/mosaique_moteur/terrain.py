"""Terrain en grille régulière (heightfield). Sert au rendu et aux collisions."""
from __future__ import annotations

import numpy as np

from .maillage import Maillage


def lisser01(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def distance_polyligne(px, pz, ligne):
    """Distance de chaque point (px, pz) à la polyligne [(x, z)], et abscisse du point le plus proche."""
    ligne = np.asarray(ligne, dtype=np.float64)
    a = ligne[:-1]
    b = ligne[1:]
    ab = b - a
    long_seg = np.linalg.norm(ab, axis=1)
    cumul = np.concatenate([[0.0], np.cumsum(long_seg)])
    P = np.stack([np.ravel(px), np.ravel(pz)], axis=1)
    meilleure = np.full(len(P), np.inf)
    abscisse = np.zeros(len(P))
    for i in range(len(a)):
        l2 = max(ab[i] @ ab[i], 1e-12)
        t = np.clip(((P - a[i]) @ ab[i]) / l2, 0.0, 1.0)
        proj = a[i] + t[:, None] * ab[i]
        d = np.linalg.norm(P - proj, axis=1)
        mieux = d < meilleure
        meilleure[mieux] = d[mieux]
        abscisse[mieux] = cumul[i] + t[mieux] * long_seg[i]
    forme = np.shape(px)
    return meilleure.reshape(forme), abscisse.reshape(forme)


def densifier(ligne, pas: float = 1.0):
    """Rééchantillonne une polyligne (x, z) ou (x, y, z) à pas régulier."""
    ligne = np.asarray(ligne, dtype=np.float64)
    seg = np.linalg.norm(np.diff(ligne[:, [0, -1]], axis=0), axis=1)
    cumul = np.concatenate([[0.0], np.cumsum(seg)])
    n = max(2, int(np.ceil(cumul[-1] / pas)) + 1)
    s = np.linspace(0, cumul[-1], n)
    return np.stack([np.interp(s, cumul, ligne[:, k]) for k in range(ligne.shape[1])], axis=1)


class Terrain:
    """Grille de nx × nz sommets, origine (x0, z0), pas en mètres. h[iz, ix]."""

    def __init__(self, x0: float, z0: float, pas: float, nx: int, nz: int):
        self.x0, self.z0, self.pas, self.nx, self.nz = float(x0), float(z0), float(pas), int(nx), int(nz)
        self.h = np.zeros((self.nz, self.nx))
        xs = self.x0 + np.arange(self.nx) * self.pas
        zs = self.z0 + np.arange(self.nz) * self.pas
        self.X, self.Z = np.meshgrid(xs, zs)

    @classmethod
    def pour_emprise(cls, taille, pas: float = 1.0) -> "Terrain":
        sx, _, sz = taille
        return cls(-sx / 2, -sz / 2, pas, int(round(sx / pas)) + 1, int(round(sz / pas)) + 1)

    # ----------------------------------------------------------------- lecture

    def hauteur(self, x, z):
        fx = np.clip((np.asarray(x, dtype=np.float64) - self.x0) / self.pas, 0, self.nx - 1.000001)
        fz = np.clip((np.asarray(z, dtype=np.float64) - self.z0) / self.pas, 0, self.nz - 1.000001)
        ix, iz = np.floor(fx).astype(int), np.floor(fz).astype(int)
        tx, tz = fx - ix, fz - iz
        h = self.h
        a = h[iz, ix] * (1 - tx) + h[iz, ix + 1] * tx
        b = h[iz + 1, ix] * (1 - tx) + h[iz + 1, ix + 1] * tx
        return a * (1 - tz) + b * tz

    def pente(self):
        """Pente en radians, par sommet."""
        gz, gx = np.gradient(self.h, self.pas)
        return np.arctan(np.hypot(gx, gz))

    # ----------------------------------------------------------- modelage

    def aplanir(self, cx: float, cz: float, rayon: float, hauteur: float, transition: float = 6.0):
        d = np.hypot(self.X - cx, self.Z - cz)
        w = 1 - lisser01((d - rayon) / transition)
        self.h = self.h * (1 - w) + hauteur * w
        return w

    def creuser_chemin(self, ligne, largeur: float, transition: float = 4.0, lissage: int = 9, profondeur: float = 0.15):
        """Aplanit le terrain le long d'une polyligne (x, z). Renvoie (masque du chemin 0..1, ligne 3D)."""
        ligne = densifier(ligne, self.pas)
        hy = self.hauteur(ligne[:, 0], ligne[:, 1])
        if lissage > 1:
            k = np.ones(lissage) / lissage
            hy = np.convolve(np.pad(hy, lissage // 2, mode="edge"), k, mode="valid")
        d, s = distance_polyligne(self.X, self.Z, ligne)
        cumul = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(ligne, axis=0), axis=1))])
        cible = np.interp(s, cumul, hy) - profondeur
        w = 1 - lisser01((d - largeur / 2) / transition)
        self.h = self.h * (1 - w) + cible * w
        masque = 1 - lisser01((d - largeur / 2 + 0.5) / 1.5)
        return masque, np.stack([ligne[:, 0], hy - profondeur, ligne[:, 1]], axis=1)

    def raccorder_seuil(self, seuil: dict, profondeur: float = 10.0, marge: float = 6.0):
        """Impose le profil déclaré du seuil sur la bordure (exact au bord, fondu vers l'intérieur).

        Contrat du protocole 0.1 : au droit du seuil, le terrain vaut pos.y + profil.
        """
        pos = np.asarray(seuil["pose"]["pos"], dtype=np.float64)
        d = np.asarray(seuil["pose"]["dir"], dtype=np.float64)
        prof = np.asarray(seuil["profil"]["hauteurs"], dtype=np.float64)
        pas = float(seuil["profil"]["pas"])
        demi = (len(prof) - 1) / 2 * pas
        # repère du seuil : avant = d (sortant), gauche = gauche en regardant vers l'extérieur
        gauche = np.array([d[2], 0.0, -d[0]])
        rx, rz = self.X - pos[0], self.Z - pos[2]
        avant = rx * d[0] + rz * d[2]  # <= 0 à l'intérieur
        lat = rx * gauche[0] + rz * gauche[2]
        # le profil est donné de gauche à droite : lat = +demi à gauche
        u = np.clip((demi - lat) / pas, 0, len(prof) - 1)
        cible = pos[1] + np.interp(u, np.arange(len(prof)), prof)
        w_prof = lisser01(1 - (-avant) / profondeur)
        w_lat = 1 - lisser01((np.abs(lat) - demi) / marge)
        w = np.where(avant <= 1e-9, w_prof * w_lat, 0.0)
        bord = (np.abs(avant) < 1e-6) & (np.abs(lat) <= demi + 1e-6)
        w[bord] = 1.0
        self.h = self.h * (1 - w) + cible * w
        return w

    # ------------------------------------------------------------- sortie

    def maillage(self, couleurs, masque_cellules=None, jupe: float = 0.0, bords=None) -> Maillage:
        """Triangulation de la grille. `jupe` ajoute un rideau vertical sous les bords (masque les fentes
        entre deux maillages voisins) ; `bords` = liste de suites d'indices de sommets (sinon le pourtour)."""
        m = self._maillage(couleurs, masque_cellules)
        if jupe > 0:
            nx, nz = self.nx, self.nz
            if bords is None:
                bords = [
                    list(range(nx)),
                    [i * nx + nx - 1 for i in range(nz)],
                    [(nz - 1) * nx + i for i in range(nx - 1, -1, -1)],
                    [i * nx for i in range(nz - 1, -1, -1)],
                ]
            pts, fcs, cls = [m.points], [m.faces], [m.couleurs]
            base = len(m.points)
            for b in bords:
                b = np.asarray(b)
                if len(b) < 2:
                    continue
                haut = m.points[b]
                bas = haut - [0, jupe, 0]
                k = len(b)
                pts.append(bas)
                cls.append(m.couleurs[b] * 0.8)
                for j in range(k - 1):
                    a0, a1 = b[j], b[j + 1]
                    c0, c1 = base + j, base + j + 1
                    fcs.append(np.array([[a0, c0, a1], [a1, c0, c1], [a0, a1, c0], [a1, c1, c0]]))
                base += k
            m = Maillage(np.concatenate(pts), np.concatenate(fcs), np.concatenate(cls))
        return m

    def _maillage(self, couleurs, masque_cellules=None) -> Maillage:
        pts = np.stack([self.X.ravel(), self.h.ravel(), self.Z.ravel()], axis=1)
        nx, nz = self.nx, self.nz
        i = np.arange(nz - 1)[:, None] * nx + np.arange(nx - 1)[None, :]
        a, b, c, d = i, i + 1, i + nx, i + nx + 1
        # alternance des diagonales pour éviter les crénelages
        alt = ((np.arange(nz - 1)[:, None] + np.arange(nx - 1)[None, :]) % 2) == 0
        t1 = np.where(alt[..., None], np.stack([a, c, b], -1), np.stack([a, c, d], -1))
        t2 = np.where(alt[..., None], np.stack([b, c, d], -1), np.stack([a, d, b], -1))
        if masque_cellules is not None:
            m = np.asarray(masque_cellules, dtype=bool)
            t1, t2 = t1[m], t2[m]
        faces = np.concatenate([t1.reshape(-1, 3), t2.reshape(-1, 3)])
        return Maillage(pts, faces, np.asarray(couleurs).reshape(-1, 3))
