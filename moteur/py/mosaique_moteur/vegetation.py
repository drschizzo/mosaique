"""Végétation et rochers à facettes, et dispersion déterministe.

Les prototypes sont détaillés (quelques centaines à deux mille triangles) : le
moteur les instancie, donc leur coût est surtout celui du GPU, pas de la mémoire.
Chaque fonction est pure : même variante, même maillage.
"""
from __future__ import annotations

import numpy as np

from . import formes
from .bruit import fbm2
from .couleurs import hex_vers_srgb as c
from .maillage import Maillage


def _rng(*cle):
    return np.random.default_rng([abs(hash_stable(k)) for k in cle])


def hash_stable(v) -> int:
    if isinstance(v, (int, np.integer)):
        return int(v)
    h = 2166136261
    for ch in str(v).encode():
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return h


def _jupe(r: float, h: float, cotes: int, y0: float, rng, couleur, creux: float = 0.72, tombant: float = 0.05) -> Maillage:
    """Un étage de conifère : cône dentelé (pointes et creux alternés), bords tombants."""
    n = 2 * cotes
    a = np.arange(n) * (2 * np.pi / n) + rng.uniform(0, np.pi)
    rr = np.where(np.arange(n) % 2 == 0, r, r * creux) * rng.uniform(0.9, 1.1, n)
    y = y0 - np.where(np.arange(n) % 2 == 0, tombant, 0.0) + rng.normal(0, 0.008, n)
    anneau = np.stack([np.cos(a) * rr, y, np.sin(a) * rr], axis=1)
    pts = np.concatenate([anneau, [[0, y0 + h, 0]], [[0, y0 + 0.02, 0]]])
    faces = [[i, n, (i + 1) % n] for i in range(n)] + [[(i + 1) % n, n + 1, i] for i in range(n)]
    m = Maillage(pts, faces, couleur)
    m.couleurs = m.couleurs * (0.72 + 0.4 * np.clip((pts[:, 1:2] - y0 + tombant) / (h + tombant), 0, 1)) * rng.uniform(0.92, 1.06, (len(pts), 1))
    return m


def conifere(variante: int = 0):
    """Sapin : tronc et six à neuf étages dentelés. Hauteur ~ 1 (à échelonner). ~500 triangles."""
    rng = _rng("conifere", variante)
    etages = 6 + variante % 4
    cotes = 14
    tr = formes.tronc(0.05, 0.03, 0.32, 8, couleur=c("#6b4a33"))
    vert = c(["#2f5d3a", "#2b5537", "#355f3c", "#2a4f35"][variante % 4])
    parts = []
    for k in range(etages):
        f = k / (etages - 1)
        y = 0.13 + 0.7 * f
        r = (0.34 - 0.25 * f) * rng.uniform(0.92, 1.08)
        parts.append(_jupe(r, 0.24 - 0.08 * f, cotes, y, rng, vert))
    parts.append(formes.cone(0.045, 0.14, 6, y0=0.86 + 0.02 * (variante % 2), couleur=vert * 1.1))
    return [(tr, "ecorce"), (Maillage.fusionner(parts), "feuillage")]


def feuillu(variante: int = 0):
    """Chêne ou hêtre : tronc, trois à quatre branches, cinq à huit masses de feuillage. ~2 000 triangles."""
    rng = _rng("feuillu", variante)
    ecorce = c("#5e4632")
    bois = [formes.tronc(0.065, 0.045, 0.46, 9, couleur=ecorce)]
    nb = 3 + variante % 2
    bouts = []
    for k in range(nb):
        ang = 2 * np.pi * k / nb + rng.uniform(-0.4, 0.4)
        base = np.array([0, rng.uniform(0.3, 0.42), 0])
        bout = np.array([np.cos(ang) * rng.uniform(0.16, 0.26), rng.uniform(0.55, 0.7), np.sin(ang) * rng.uniform(0.16, 0.26)])
        bois.append(formes.cylindre(base, bout, 0.03, 0.014, 6, couleur=ecorce))
        bouts.append(bout)
    bouts.append(np.array([0, 0.75, 0]))
    vert = c(["#4f7a35", "#5a8338", "#46702f", "#628a3c"][variante % 4])
    blobs = []
    for k in range(5 + variante % 4):
        centre = bouts[k % len(bouts)] + rng.normal(0, 0.06, 3) * [1, 0.6, 1]
        r = rng.uniform(0.15, 0.26)
        b = formes.bosseler(formes.icosphere(r, 2), r * 0.22, 5.0, 31 + variante * 7 + k, octaves=2)
        b = b.echelonner((1, rng.uniform(0.75, 0.95), 1)).translater(centre)
        blobs.append(b)
    f = Maillage.fusionner(blobs).teinter(vert)
    f.couleurs = f.couleurs * (0.62 + 0.5 * np.clip((f.points[:, 1:2] - 0.4) / 0.5, 0, 1)) * rng.uniform(0.9, 1.08, (len(f.points), 1))
    return [(Maillage.fusionner(bois), "ecorce"), (f, "feuillage")]


def fougere(variante: int = 0):
    """Touffe de frondes arquées, double face. ~250 triangles."""
    rng = _rng("fougere", variante)
    frondes = []
    n = 7 + variante % 3
    for k in range(n):
        ang = 2 * np.pi * k / n + rng.uniform(-0.25, 0.25)
        L = rng.uniform(0.4, 0.62)
        t = np.linspace(0, 1, 7)
        axe = np.stack([np.cos(ang) * L * t, L * 0.9 * t * (1.15 - t), np.sin(ang) * L * t], axis=1)
        lat = np.array([-np.sin(ang), 0, np.cos(ang)]) * (0.1 * np.sin(np.pi * np.clip(t * 1.1, 0, 1)))[:, None]
        pts = np.concatenate([axe + lat, axe - lat])
        m = len(t)
        faces = []
        for i in range(m - 1):
            faces += [[i, i + 1, m + i], [i + 1, m + i + 1, m + i]]
        teinte = c("#5d8a3c") * rng.uniform(0.85, 1.12)
        cols = np.tile(teinte, (2 * m, 1)) * (0.75 + 0.35 * np.concatenate([t, t]))[:, None]
        frondes.append(formes.double_face(Maillage(pts, faces, cols)))
    return [(Maillage.fusionner(frondes), "feuillage")]


def herbe(variante: int = 0, teinte="#6f9a45"):
    """Touffe de brins coudés, double face. ~60 triangles."""
    rng = _rng("herbe", variante)
    brins = []
    for k in range(9):
        ang = rng.uniform(0, 2 * np.pi)
        h = rng.uniform(0.22, 0.45)
        pench = rng.uniform(0.05, 0.16)
        d = np.array([np.cos(ang), 0, np.sin(ang)])
        lat = np.array([-d[2], 0, d[0]]) * 0.018
        o = d * rng.uniform(0, 0.08)
        bas, milieu, haut = o, o + d * pench * 0.4 + [0, h * 0.55, 0], o + d * pench + [0, h, 0]
        pts = np.array([bas - lat, bas + lat, milieu - lat * 0.7, milieu + lat * 0.7, haut])
        col = c(teinte) * rng.uniform(0.82, 1.15)
        cols = np.array([col * 0.6, col * 0.6, col * 0.9, col * 0.9, col * 1.15])
        brins.append(formes.double_face(Maillage(pts, [[0, 1, 2], [1, 3, 2], [2, 3, 4]], cols)))
    return [(Maillage.fusionner(brins), "feuillage")]


def fleurs(variante: int = 0, couleur="#e8d26a"):
    """Touffe d'herbe et trois à cinq corolles. ~140 triangles."""
    rng = _rng("fleurs", variante)
    (base, _), = herbe(variante + 50, "#78a24c")
    tetes = []
    for k in range(3 + variante % 3):
        ang = rng.uniform(0, 2 * np.pi)
        p = np.array([np.cos(ang) * 0.06, rng.uniform(0.3, 0.5), np.sin(ang) * 0.06])
        tige = formes.cylindre(p * [0.3, 0, 0.3], p, 0.006, 0.005, 3, couleur=c("#4d7a33"), bouchon=False)
        tete = formes.icosphere(0.035, 0, couleur=c(couleur) * rng.uniform(0.85, 1.1)).echelonner((1, 0.5, 1)).translater(p)
        tetes += [tige, tete]
    return [(Maillage.fusionner([base] + tetes), "feuillage")]


def buisson(variante: int = 0, teinte="#6d7f3a"):
    """Deux à trois masses bosselées. ~500 triangles."""
    rng = _rng("buisson", variante)
    masses = []
    for k in range(2 + variante % 2):
        r = rng.uniform(0.32, 0.5)
        b = formes.bosseler(formes.icosphere(r, 2 if k == 0 else 1), r * 0.25, 3.0, 5 + variante * 3 + k, octaves=2)
        masses.append(b.echelonner((1, 0.65, 1)).translater((rng.uniform(-0.2, 0.2), 0.2, rng.uniform(-0.2, 0.2))))
    m = Maillage.fusionner(masses).teinter(c(teinte))
    m.couleurs = m.couleurs * (0.7 + 0.45 * np.clip(m.points[:, 1:2] / 0.5, 0, 1)) * rng.uniform(0.9, 1.08, (len(m.points), 1))
    return [(m, "feuillage")]


def rocher(variante: int = 0, teinte="#8a877f"):
    """Rocher instanciable. ~320 triangles."""
    r = formes.bosseler(formes.icosphere(0.5, 2), 0.16, 2.2, 101 + variante * 13, octaves=3).echelonner((1.0, 0.7, 0.85)).translater((0, 0.18, 0))
    m = r.teinter(c(teinte))
    m.couleurs = m.couleurs * (0.78 + 0.32 * np.clip(m.points[:, 1:2] / 0.6, 0, 1))
    return [(m, "roche")]


def rocher_unique(rng, taille: float, teinte="#8a877f", subdivisions: int = 2, aplati: float = 0.7) -> Maillage:
    """Rocher non instancié (géométrie propre) : forme, bosses et teinte tirées au hasard."""
    graine = int(rng.integers(0, 2**31 - 1))
    r = formes.bosseler(formes.icosphere(0.5, subdivisions), 0.18, rng.uniform(1.6, 2.8), graine, octaves=3)
    r = r.echelonner((rng.uniform(0.8, 1.2), aplati * rng.uniform(0.8, 1.2), rng.uniform(0.7, 1.1))).tourner_y(rng.uniform(0, 2 * np.pi))
    r = r.echelonner(taille).translater((0, 0.15 * taille, 0))
    m = r.teinter(c(teinte) * rng.uniform(0.85, 1.1))
    m.couleurs = np.clip(m.couleurs * (0.75 + 0.35 * np.clip((m.points[:, 1:2]) / max(taille * 0.6, 1e-6), 0, 1)) * rng.uniform(0.94, 1.04, (len(m.points), 1)), 0, 1)
    return m


def tronc_couche(rng, longueur: float, rayon: float, teinte="#6a5038") -> Maillage:
    """Arbre mort couché : fût bosselé en quatre tronçons, chicots, mousse sur le dessus."""
    ang = rng.uniform(0, 2 * np.pi)
    d = np.array([np.cos(ang), 0, np.sin(ang)])
    pts = [d * (-longueur / 2 + longueur * k / 4) + [0, rayon * 0.8 + rng.normal(0, 0.04), 0] for k in range(5)]
    morceaux = [formes.cylindre(pts[k], pts[k + 1], rayon * (1 - 0.1 * k), rayon * (0.9 - 0.1 * k), 9, couleur=c(teinte) * rng.uniform(0.85, 1.1)) for k in range(4)]
    for k in range(3):
        p = pts[1 + k]
        dir_ = np.array([rng.normal(), rng.uniform(0.3, 1.0), rng.normal()])
        morceaux.append(formes.cylindre(p, p + dir_ / np.linalg.norm(dir_) * rayon * rng.uniform(1.5, 3.0), rayon * 0.25, rayon * 0.08, 5, couleur=c(teinte)))
    m = Maillage.fusionner(morceaux)
    mousse = np.clip((m.points[:, 1] - rayon * 1.3) / (rayon * 0.5), 0, 1)[:, None]
    m.couleurs = m.couleurs * (1 - mousse) + c("#56702f") * mousse
    return m


def cactus(variante: int = 0):
    """Cierge à côtes, deux ou trois bras coudés. ~400 triangles."""
    rng = _rng("cactus", variante)
    vert = c("#5f7d4a")
    corps = _cierge(np.zeros(3), np.array([0, 1.0, 0]), 0.12, 10, vert)
    bras = []
    for k in range(2 + variante % 2):
        ang = 2 * np.pi * k / (2 + variante % 2) + rng.uniform(-0.3, 0.3)
        d = np.array([np.cos(ang), 0, np.sin(ang)])
        y = rng.uniform(0.35, 0.6)
        coude = d * 0.2 + [0, y + 0.04, 0]
        bras.append(formes.cylindre([0, y, 0], coude, 0.06, 0.06, 8, couleur=vert, bouchon=False))
        bras.append(_cierge(coude, coude + [0, rng.uniform(0.2, 0.35), 0], 0.065, 8, vert))
    return [(Maillage.fusionner([corps] + bras), "feuillage")]


def _cierge(a, b, r, cotes, couleur) -> Maillage:
    """Fût à côtes (rayons alternés), coiffé d'un dôme."""
    n = 2 * cotes
    ang = np.arange(n) * (2 * np.pi / n)
    rr = np.where(np.arange(n) % 2 == 0, r, r * 0.82)
    anneaux = []
    hs = np.linspace(0, 1, 4)
    for t in hs:
        p = np.asarray(a) + (np.asarray(b) - a) * t
        anneaux.append(np.stack([p[0] + np.cos(ang) * rr, np.full(n, p[1]), p[2] + np.sin(ang) * rr], axis=1))
    sommet = np.asarray(b) + [0, r * 0.8, 0]
    pts = np.concatenate(anneaux + [[sommet]])
    faces = []
    for k in range(len(hs) - 1):
        for i in range(n):
            j = (i + 1) % n
            a0, a1, b0, b1 = k * n + i, k * n + j, (k + 1) * n + i, (k + 1) * n + j
            faces += [[a0, b0, a1], [a1, b0, b1]]
    top = (len(hs) - 1) * n
    faces += [[top + i, len(pts) - 1, top + (i + 1) % n] for i in range(n)]
    m = Maillage(pts, faces, couleur)
    m.couleurs = m.couleurs * np.where(np.arange(len(pts)) % 2 == 0, 1.08, 0.8)[:, None]
    return m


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
