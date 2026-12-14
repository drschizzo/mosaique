"""Marches et terra incognita : la bande entre deux régions appartient à l'atlas.

Le sur-moteur la construit au build à partir des seuils seulement (descripteurs,
pose, profil) : modifier l'intérieur d'une région ne change aucune marche.
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import numpy as np

from mosaique_moteur import Terrain, fbm2, graine_de
from mosaique_moteur import usd as musd
from mosaique_moteur.couleurs import hex_vers_srgb as c, melanger
from mosaique_moteur.taxonomie import SOLS, VEGETATIONS, compatibles
from mosaique_moteur.terrain import distance_polyligne, lisser01

from . import VERSION
from .commun import MOTEUR_PY, PLUGIN_USD, ErreurContrat, ecrire, empreinte_fichiers, json_stable, sha256, sources_python
from .region import points_profil

VERSION_MARCHE = "0.1.0"


# --------------------------------------------------------------------- écart


def _jaccard(a, b):
    a, b = set(a or []), set(b or [])
    return len(a & b) / len(a | b) if a | b else 1.0


def heure_seuil(d: dict, heure_monde: float) -> float:
    l = d.get("lumiere", {})
    return float(l["valeur"]) if l.get("heure") == "imposee" and "valeur" in l else heure_monde


def ecart(da: dict, db: dict, heure_monde: float) -> tuple[float, dict]:
    """Distance entre deux descripteurs de seuil, dans [0, 1]. Choisit l'archétype et la longueur."""
    dh = abs(heure_seuil(da, heure_monde) - heure_seuil(db, heure_monde))
    dh = min(dh, 24 - dh)
    parts = {
        "sol": 1 - _jaccard(da.get("sol"), db.get("sol")),
        "vegetation": 1 - _jaccard(da.get("vegetation"), db.get("vegetation")),
        "tags": 1 - _jaccard(da.get("tags"), db.get("tags")),
        "lumiere": min(1.0, dh / 12),
        "epoque": 0.0 if da.get("epoque") == db.get("epoque") else 1.0,
    }
    poids = {"sol": 0.25, "vegetation": 0.2, "tags": 0.25, "lumiere": 0.15, "epoque": 0.15}
    score = sum(parts[k] * poids[k] for k in parts)
    return round(score, 4), {k: round(v, 4) for k, v in parts.items()}


def choisir_archetype(score: float, da: dict, db: dict) -> str:
    if abs(math.log(da.get("echelle", 1) / db.get("echelle", 1))) > math.log(1.5):
        return "zoom"
    if score < 0.3:
        return "interpolation"
    if score < 0.85:
        return "element-naturel"
    return "architectural"


# ------------------------------------------------------------ placement (= TS)


def angle_de(v):
    return math.atan2(v[0], v[2])


def tourner_y(theta, p):
    co, si = math.cos(theta), math.sin(theta)
    return np.array([co * p[0] + si * p[2], p[1], -si * p[0] + co * p[2]])


def accoler(pa: dict, pb: dict):
    """Placement de B dans le repère de A quand le port pb s'accole au port pa (cf. sur-moteur/src/monde/Graphe.ts)."""
    theta = angle_de([-pa["dir"][0], 0, -pa["dir"][2]]) - angle_de(pb["dir"])
    r = tourner_y(theta, pb["pos"])
    return theta, np.array(pa["pos"], dtype=np.float64) - r


def profil_dans(port_local: dict, port_region: dict):
    """Points du profil du seuil de la région, exprimés dans le repère de la marche."""
    theta, t = accoler(port_local, port_region)
    pts = points_profil(port_region["descripteur"])
    return np.array([tourner_y(theta, p) + t for p in pts])


# ------------------------------------------------------------------ couloir


class Couloir:
    """Bande de terrain le long d'un axe : base commune des marches et des terra incognita."""

    def __init__(self, axe: np.ndarray, pas_axe: float):
        self.axe = axe  # (n, 2) x, z
        self.ds = pas_axe
        d = np.gradient(axe, axis=0)
        self.cap = d / np.linalg.norm(d, axis=1, keepdims=True)
        seg = np.linalg.norm(np.diff(axe, axis=0), axis=1)
        self.s = np.concatenate([[0.0], np.cumsum(seg)])
        self.L = float(self.s[-1])

    def au(self, s):
        """Point, cap et gauche de l'axe à l'abscisse s."""
        x = np.interp(s, self.s, self.axe[:, 0])
        z = np.interp(s, self.s, self.axe[:, 1])
        hx = np.interp(s, self.s, self.cap[:, 0])
        hz = np.interp(s, self.s, self.cap[:, 1])
        n = np.hypot(hx, hz)
        hx, hz = hx / n, hz / n
        return x, z, hx, hz, hz, -hx  # gauche = haut × cap

    def coordonnees(self, X, Z):
        """(s, u, avant_debut, apres_fin) pour chaque point : abscisse, décalage latéral signé."""
        _, s = distance_polyligne(X, Z, self.axe)
        x, z, hx, hz, gx, gz = self.au(s)
        u = (X - x) * gx + (Z - z) * gz
        a0 = (X - self.axe[0, 0]) * self.cap[0, 0] + (Z - self.axe[0, 1]) * self.cap[0, 1]
        a1 = (X - self.axe[-1, 0]) * self.cap[-1, 0] + (Z - self.axe[-1, 1]) * self.cap[-1, 1]
        return s, u, a0, a1

    def grille(self, marge: float) -> Terrain:
        lo = np.floor(self.axe.min(axis=0) - marge)
        hi = np.ceil(self.axe.max(axis=0) + marge)
        return Terrain(lo[0], lo[1], 1.0, int(hi[0] - lo[0]) + 1, int(hi[1] - lo[1]) + 1)

    def zone(self, demi_largeur, pas=2.0):
        ss = np.concatenate([np.arange(0, self.L, pas), [self.L]])
        x, z, hx, hz, gx, gz = self.au(ss)
        w = demi_largeur(ss)
        g = np.stack([x + gx * w, z + gz * w], axis=1)
        d = np.stack([x - gx * w, z - gz * w], axis=1)
        return np.concatenate([g, d[::-1]])


def interp_profil(pts_u, pts_h, u, pente=0.9):
    """Profil latéral prolongé au-delà de son étendue par des talus montants."""
    o = np.argsort(pts_u)
    pu, ph = pts_u[o], pts_h[o]
    h = np.interp(u, pu, ph)
    h = np.where(u < pu[0], ph[0] + (pu[0] - u) * pente, h)
    h = np.where(u > pu[-1], ph[-1] + (u - pu[-1]) * pente, h)
    return h


def _bosse(s, centre, largeur):
    x = np.clip((s - centre) / largeur, -1, 1)
    return np.cos(x * np.pi / 2) ** 2


# ------------------------------------------------------------- col (moyen)


def axe_col(L: float, virage_total: float, graine: int, ds: float = 0.5):
    """Axe en trois virages (dont un S dans la gorge), cap final exactement `virage_total`, fin sur la grille."""
    rng = np.random.Generator(np.random.PCG64(graine))
    s = np.arange(0, L + ds / 2, ds)
    c1, c2, c3 = (0.27 + rng.uniform(-0.03, 0.03)) * L, 0.5 * L, (0.71 + rng.uniform(-0.03, 0.03)) * L
    w = 0.11 * L
    b1, b2, b3 = _bosse(s, c1, w), _bosse(s, c2, w * 0.8), _bosse(s, c3, w)
    contre = 1.0 * np.sign(virage_total)  # radians, virage inverse dans la gorge
    I13 = (b1.sum() + b3.sum()) * ds
    A = (virage_total + contre) / I13
    B = contre / (b2.sum() * ds)
    kappa = A * (b1 + b3) - B * b2
    cap = np.concatenate([[0.0], np.cumsum(kappa[:-1]) * ds])
    cap = cap * (virage_total / cap[-1])
    x = np.concatenate([[0.0], np.cumsum(np.sin(cap[:-1])) * ds])
    z = np.concatenate([[0.0], np.cumsum(np.cos(cap[:-1])) * ds])
    axe = np.stack([x, z], axis=1)
    # la fin tombe sur un nœud de la grille : glissement doux, dernier tronçon translaté rigidement
    delta = np.round(axe[-1]) - axe[-1]
    k = lisser01((s - 0.25 * L) / (0.55 * L))
    axe = axe + k[:, None] * delta[None, :]
    return axe


def construire_col(liaison: dict, port_a: dict, port_b: dict, ecart_score: float, rep: Path, graine: int):
    da, db = port_a["descripteur"], port_b["descripteur"]
    L = float(liaison.get("longueur", round(150 + 80 * ecart_score)))
    rng = np.random.Generator(np.random.PCG64(graine))
    virage = (np.pi / 2) * (1 if rng.uniform() < 0.5 else -1)
    axe = axe_col(L, virage, graine)
    co = Couloir(axe, 0.5)
    L = co.L
    denivele = float(liaison.get("denivele", -6.0))
    crete = 14.0

    def altitude(s):
        return denivele * lisser01(s / L) + crete * np.sin(np.pi * np.clip(s / L, 0, 1)) ** 2

    # ports de la marche : a à l'origine (vers A), b au bout (vers B)
    pa_m = {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]}
    fin = axe[-1]
    cap_fin = [round(float(co.cap[-1, 0]), 6) + 0.0, 0.0, round(float(co.cap[-1, 1]), 6) + 0.0]
    pb_m = {"pos": [float(fin[0]), float(altitude(L)), float(fin[1])], "dir": cap_fin}
    prof_a = profil_dans(pa_m, port_a)
    prof_b = profil_dans(pb_m, port_b)
    _, _, _, _, g0x, g0z = co.au(0.0)
    _, _, _, _, g1x, g1z = co.au(L)
    ua = (prof_a[:, 0] - 0) * g0x + (prof_a[:, 2] - 0) * g0z
    ub = (prof_b[:, 0] - fin[0]) * g1x + (prof_b[:, 2] - fin[1]) * g1z
    ha = prof_a[:, 1] - 0.0
    hb = prof_b[:, 1] - pb_m["pos"][1]
    sol_a = np.mean([c(SOLS.get(x, "#8a8580")) for x in da["sol"]], axis=0)
    sol_b = np.mean([c(SOLS.get(x, "#8a8580")) for x in db["sol"]], axis=0)

    t = co.grille(40.0)
    X, Z = t.X, t.Z
    s, u, a0, a1 = co.coordonnees(X, Z)
    gorge = _bosse(s, 0.5 * L, 0.24 * L)
    fond = (da["pose"]["largeur"] / 2 + 1.2) * (1 - lisser01(s / (0.4 * L))) + (db["pose"]["largeur"] / 2 + 1.2) * lisser01((s - 0.6 * L) / (0.4 * L))
    fond = np.maximum(fond, 2.6 + 0.8 * (1 - gorge))
    murs = 10.0 + 24.0 * gorge
    raideur = 7.0 - 3.5 * gorge
    n1 = fbm2(X, Z, graine % 100000, 4, 14.0)
    n2 = fbm2(X, Z, graine % 100000 + 7, 3, 4.0)
    au = np.abs(u)
    section = murs * lisser01((au - fond) / raideur) + (au > fond) * (2.5 * n1 + 0.8 * n2) * lisser01((au - fond) / 3)
    section += 6.0 * lisser01((au - fond - raideur) / 14) * (1 + 0.3 * n1)
    # raccords exacts aux deux bouts : les profils des seuils, prolongés en talus
    wa = 1 - lisser01(s / 28.0)
    wb = lisser01((s - (L - 28.0)) / 28.0)
    section = section * (1 - wa) + interp_profil(ua, ha, u) * wa
    section = section * (1 - wb) + interp_profil(ub, hb, u) * wb
    t.h = altitude(s) + section
    # bouts : exactement le profil (pas de lissage ni de bruit sur la couture)
    bord_a = np.abs(a0) < 1e-6
    bord_b = np.abs(a1) < 1e-6
    t.h[bord_a] = interp_profil(ua, ha, u[bord_a])
    t.h[bord_b] = pb_m["pos"][1] + interp_profil(ub, hb, u[bord_b])

    valide = (a0 >= -1e-6) & (a1 <= 1e-6) & (au <= 34)
    cell = valide[:-1, :-1] & valide[1:, :-1] & valide[:-1, 1:] & valide[1:, 1:]

    # couleurs : la forêt s'éclaircit, la roche monte
    k = lisser01((s - 0.25 * L) / (0.5 * L))
    sol = melanger(sol_a, sol_b, k)
    roche = melanger(c("#7f7b72"), c("#a8603f"), k)
    pente = t.pente()
    col = melanger(sol, roche, lisser01((pente - 0.5) / 0.3) + 0.6 * gorge * lisser01((au - fond) / 4))
    col = col * (0.9 + 0.1 * n2)[..., None]
    chemin = 1 - lisser01((au - 1.0) / 1.2)
    col = melanger(col, melanger(c("#9c7d55"), c("#e2c89c"), k), chemin * 0.7 * (1 - gorge * 0.5))

    stage = musd.nouveau_layer(str(rep / "region.usda"), "/Marche")
    bords = [
        [int(i) for i in np.flatnonzero(bord_a.ravel() & valide.ravel())],
        [int(i) for i in np.flatnonzero(bord_b.ravel() & valide.ravel())],
    ]
    musd.ecrire_terrain(stage, "/Marche/Sol", t, col.reshape(-1, 3), masque_cellules=cell, jupe=10.0, bords=[_ordonner(b, t) for b in bords])
    # axe 3D
    ss = np.concatenate([np.arange(0, L, 2.0), [L]])
    x, z, *_ = co.au(ss)
    pts_axe = np.stack([x, t.hauteur(x, z), z], axis=1)
    musd.ecrire_chemin(stage, "/Marche/Chemins/Axe", pts_axe, role="axe")
    zone = co.zone(lambda q: np.interp(q, co.s, np.interp(co.s, [0, 0.4 * L, 0.5 * L, 0.6 * L, L], [da["pose"]["largeur"] / 2 + 2.6, 4.2, 3.8, 4.2, db["pose"]["largeur"] / 2 + 2.6])))
    musd.ecrire_zone(stage.GetPrimAtPath("/Marche"), zone)
    _seuils(stage, pa_m, pb_m, da, db)

    # végétation des deux rives, qui se raréfie vers la gorge ; rochers partout
    _vegetation(stage, t, co, rng, da.get("vegetation", []), lambda q: 0.55 * (1 - lisser01(q / (0.42 * L))), "VegetationA")
    _vegetation(stage, t, co, rng, db.get("vegetation", []), lambda q: 0.4 * lisser01((q - 0.58 * L) / (0.42 * L)), "VegetationB")
    _rochers(stage, t, co, rng, L, roche_a="#85817a", roche_b="#a86446")
    _couvert(stage, t, co, rng, L, "#6f9a45", "#b8a86a")
    _eboulis(stage, t, co, rng, L, "#85817a", "#a86446")
    stage.GetRootLayer().Save()
    return {"longueur": round(L, 2), "virage": round(float(np.degrees(virage)), 1), "denivele": denivele, "bascule": 0.5}


def _ordonner(indices, t: Terrain):
    """Sommets d'un bord, dans l'ordre le long du bord (pour la jupe)."""
    if not indices:
        return indices
    pts = np.array([[t.X.ravel()[i], t.Z.ravel()[i]] for i in indices])
    d = pts - pts.mean(axis=0)
    axe = np.linalg.svd(d, full_matrices=False)[2][0]
    return [indices[i] for i in np.argsort(d @ axe)]


def _seuils(stage, pa_m, pb_m, da, db):
    from pxr import Gf, Sdf

    for nom, p, d in (("A", pa_m, da), ("B", pb_m, db)):
        prim = stage.DefinePrim(f"/Marche/Seuils/{nom}", "MosaiqueSeuil")
        prim.GetAttribute("mosaique:id").Set(nom.lower())
        prim.GetAttribute("mosaique:genre").Set(d["genre"])
        prim.GetAttribute("mosaique:largeur").Set(float(d["pose"]["largeur"]))
        prim.GetAttribute("mosaique:dir").Set(Gf.Vec3d(*p["dir"]))
        from pxr import UsdGeom

        UsdGeom.Xformable(prim).AddTranslateOp().Set(Gf.Vec3d(*[round(v, 4) for v in p["pos"]]))


def _vegetation(stage, t, co, rng, noms, densite, nom):
    from mosaique_moteur import vegetation as veg

    noms = [n for n in noms if n in VEGETATIONS]
    if not noms:
        return
    protos, infos = [], []
    for i, n in enumerate(noms):
        fab, emin, emax, coll, _grand = VEGETATIONS[n]
        chemin = f"/Marche/{nom}/Prototypes/{n.replace('-', '_').capitalize()}"
        musd.ecrire_prototype(stage, chemin, fab(i), collision_rayon=coll, collision_hauteur=0.5)
        protos.append(chemin)
        infos.append((emin, emax))

    def dens(x, z):
        s, u, a0, a1 = co.coordonnees(x, z)
        au = np.abs(u)
        return densite(s) * (au > 5.5) * (au < 28) * (a0 > 2) * (a1 < -2)

    pos = veg.disperser(t, rng, 2.7, dens)
    if not len(pos):
        return
    k = len(pos)
    idx = rng.integers(0, len(protos), k)
    ech = np.array([rng.uniform(*infos[i]) for i in idx])
    musd.ecrire_instancier(stage, f"/Marche/{nom}", protos, idx, pos - [0, 0.15, 0], rng.uniform(0, 2 * np.pi, k), ech, melanger(np.ones(3), c("#d0d0a0"), rng.uniform(0, 0.5, k)))


def _rochers(stage, t, co, rng, L, roche_a, roche_b):
    from mosaique_moteur import vegetation as veg

    protos = []
    for v in range(3):
        chemin = f"/Marche/Rochers/Prototypes/Rocher{v}"
        musd.ecrire_prototype(stage, chemin, veg.rocher(v, "#ffffff"), collision_rayon=0.42, collision_hauteur=0.6)
        protos.append(chemin)

    def dens(x, z):
        s, u, a0, a1 = co.coordonnees(x, z)
        au = np.abs(u)
        return (0.15 + 0.35 * _bosse(s, 0.5 * L, 0.3 * L)) * (au > 3.2) * (au < 22) * (a0 > 1) * (a1 < -1)

    pos = veg.disperser(t, rng, 4.0, dens)
    k = len(pos)
    if not k:
        return
    s, *_ = co.coordonnees(pos[:, 0], pos[:, 2])
    teinte = melanger(c(roche_a), c(roche_b), lisser01((s - 0.3 * L) / (0.4 * L)))
    musd.ecrire_instancier(stage, "/Marche/Rochers", protos, rng.integers(0, 3, k), pos - [0, 0.2, 0], rng.uniform(0, 2 * np.pi, k), rng.uniform(0.8, 3.2, k), teinte)


def _couvert(stage, t, co, rng, L, herbe_a, herbe_b):
    """Herbe du sol : verte côté A, sèche côté B, rare au col. Courte portée, sans ombre."""
    from mosaique_moteur import vegetation as veg

    protos = []
    for v in range(3):
        chemin = f"/Marche/Couvert/Prototypes/Touffe{v}"
        musd.ecrire_prototype(stage, chemin, veg.herbe(20 + v, "#ffffff"))
        protos.append(chemin)

    def dens(x, z):
        s, u, a0, a1 = co.coordonnees(x, z)
        au = np.abs(u)
        return (0.7 - 0.5 * _bosse(s, 0.5 * L, 0.25 * L)) * (au > 2.0) * (au < 26) * (a0 > 1) * (a1 < -1)

    pos = veg.disperser(t, rng, 0.8, dens)
    k = len(pos)
    if not k:
        return
    s, *_ = co.coordonnees(pos[:, 0], pos[:, 2])
    teinte = melanger(c(herbe_a), c(herbe_b), lisser01((s - 0.35 * L) / (0.3 * L))) * rng.uniform(0.85, 1.1, (k, 1))
    musd.ecrire_instancier(stage, "/Marche/Couvert", protos, rng.integers(0, 3, k), pos - [0, 0.05, 0], rng.uniform(0, 2 * np.pi, k), rng.uniform(0.6, 1.3, k), teinte, portee=45, ombre=False)


def _eboulis(stage, t, co, rng, L, roche_a, roche_b):
    """Éboulis du col : géométrie propre (non instanciée), surtout autour de la gorge."""
    from mosaique_moteur import vegetation as veg
    from mosaique_moteur.maillage import Maillage

    def dens(x, z):
        s, u, a0, a1 = co.coordonnees(x, z)
        au = np.abs(u)
        return (0.1 + 0.6 * _bosse(s, 0.5 * L, 0.3 * L)) * (au > 3.5) * (au < 24) * (a0 > 1) * (a1 < -1)

    pos = veg.disperser(t, rng, 1.4, dens)
    if not len(pos):
        return
    s_tous, *_ = co.coordonnees(pos[:, 0], pos[:, 2])
    pierres = []
    for (x, y, z), si in zip(pos, s_tous):
        teinte = melanger(c(roche_a), c(roche_b), lisser01((si - 0.3 * L) / (0.4 * L)))
        taille = rng.uniform(0.25, 1.2)
        m = veg.rocher_unique(rng, taille, "#ffffff", subdivisions=1 if taille < 0.7 else 2)
        m.couleurs = np.clip(m.couleurs * teinte, 0, 1)
        pierres.append(m.translater((x, y - 0.1 * taille, z)))
    if pierres:
        musd.ecrire_maillage(stage, "/Marche/Eboulis", Maillage.fusionner(pierres), "roche")


# --------------------------------------------------------- terra incognita


def construire_terra_usd(region: str, port: dict, rep: Path, graine: int):
    """Le seuil libre se prolonge en un chemin qui s'efface dans la brume : une invitation à créer la suite."""
    d = port["descripteur"]
    L = 46.0
    axe = np.stack([np.zeros(93), np.arange(93) * 0.5], axis=1)
    co = Couloir(axe, 0.5)
    pa_m = {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]}
    prof = profil_dans(pa_m, port)
    ua = prof[:, 0]
    ha = prof[:, 1]
    t = co.grille(30.0)
    X, Z = t.X, t.Z
    s, u, a0, a1 = co.coordonnees(X, Z)
    efface = lisser01(s / L)
    n = fbm2(X, Z, graine % 100000, 3, 10.0)
    t.h = interp_profil(ua, ha, u) * (1 - 0.85 * efface) + 1.2 * n * efface - 1.5 * efface
    bord = np.abs(a0) < 1e-6
    t.h[bord] = interp_profil(ua, ha, u[bord])
    valide = (a0 >= -1e-6) & (a1 <= 1e-6) & (np.abs(u) <= 26)
    cell = valide[:-1, :-1] & valide[1:, :-1] & valide[:-1, 1:] & valide[1:, 1:]
    sol = np.mean([c(SOLS.get(x, "#8a8580")) for x in d["sol"]], axis=0)
    col = melanger(sol, c("#d7dadd"), efface ** 0.7)
    chemin = (1 - lisser01((np.abs(u) - 1.0) / 1.2)) * (1 - efface)
    col = melanger(col, c("#9c7d55"), chemin * 0.7)
    stage = musd.nouveau_layer(str(rep / "region.usda"), "/Marche")
    musd.ecrire_terrain(stage, "/Marche/Sol", t, col.reshape(-1, 3), masque_cellules=cell, jupe=10.0, bords=[_ordonner([int(i) for i in np.flatnonzero(bord.ravel() & valide.ravel())], t)])
    pts = np.stack([axe[::4, 0], [t.hauteur(x, z) for x, z in axe[::4]], axe[::4, 1]], axis=1)
    musd.ecrire_chemin(stage, "/Marche/Chemins/Axe", pts, role="axe")
    musd.ecrire_zone(stage.GetPrimAtPath("/Marche"), co.zone(lambda q: d["pose"]["largeur"] / 2 + 2.0 + 4.0 * lisser01(q / L), 2.0))
    from pxr import Gf, UsdGeom

    prim = stage.DefinePrim("/Marche/Seuils/A", "MosaiqueSeuil")
    prim.GetAttribute("mosaique:id").Set("a")
    prim.GetAttribute("mosaique:genre").Set(d["genre"])
    prim.GetAttribute("mosaique:largeur").Set(float(d["pose"]["largeur"]))
    prim.GetAttribute("mosaique:dir").Set(Gf.Vec3d(0, 0, -1))
    UsdGeom.Xformable(prim).AddTranslateOp().Set(Gf.Vec3d(0, 0, 0))
    rng = np.random.Generator(np.random.PCG64(graine))
    _vegetation(stage, t, co, rng, d.get("vegetation", []), lambda q: 0.5 * (1 - lisser01(q / (0.7 * L))), "Vegetation")
    stage.GetRootLayer().Save()
    return {"longueur": L, "bascule": 1.0}


# ------------------------------------------------------------------- build


def _cle(*parts) -> str:
    fichiers = sources_python(MOTEUR_PY) + sources_python(Path(__file__).parent) + list(PLUGIN_USD.iterdir())
    return sha256((empreinte_fichiers(fichiers) + json.dumps(parts, sort_keys=True)).encode())


def _exporter(rep: Path, noeud: dict):
    from pxr import Usd

    from .export import Exporteur

    stage = Usd.Stage.Open(str(rep / "usd" / "region.usda"))
    ex = Exporteur(stage, "/Marche")
    detail = ex.detail()
    f = rep / "fichiers"
    ecrire(f / "detail.glb", detail)
    ecrire(f / "sol.bin", ex.sol["hauteurs"].astype("<f4").tobytes())
    noeud.update(
        {
            "zone": ex.zone(None),
            "sol": {k: v for k, v in ex.sol.items() if k != "hauteurs"} | {"fichier": "sol.bin"},
            "obstacles": ex.obstacles,
            "ports": ex.ports,
            "chemins": {"Axe": ex.chemins["Axe"]},
            "interactifs": [],
            "instances": [],
            "triangles": {"detail": ex.triangles, "uniques": ex.triangles_uniques, "lointain": 0},
            "charge": {"instances": ex.nb_instances, "tuiles": ex.nb_tuiles, "gpuOctets": ex.octets_gpu},
            "fichiers": {n: {"chemin": n, "sha256": sha256((f / n).read_bytes()), "octets": (f / n).stat().st_size} for n in ("detail.glb", "sol.bin")},
        }
    )
    return noeud


def construire_marche(liaison: dict, port_a: dict, port_b: dict, cache: Path, journal=print, heure_monde: float = 12.0):
    da, db = port_a["descripteur"], port_b["descripteur"]
    if not compatibles(da["genre"], db["genre"]):
        raise ErreurContrat(f"liaison {liaison['id']} : genres incompatibles {da['genre']} / {db['genre']}")
    mid = liaison["id"]
    cle = _cle(VERSION, VERSION_MARCHE, liaison, port_a, port_b, heure_monde)
    rep = cache / "marches" / mid
    if (rep / "cle").exists() and (rep / "cle").read_text() == cle:
        return json.loads((rep / "noeud.json").read_text(encoding="utf-8")), rep, False
    journal(f"  marche {mid} : construction")
    if rep.exists():
        shutil.rmtree(rep)
    (rep / "usd").mkdir(parents=True)
    score, parts = ecart(da, db, heure_monde)
    voulu = liaison.get("archetype", "auto")
    archetype = choisir_archetype(score, da, db) if voulu == "auto" else voulu
    remarque = None
    if archetype != "element-naturel":
        remarque = f"archétype « {archetype} » non disponible dans le générateur v0 : repli sur « element-naturel »"
        journal(f"    {remarque}")
    graine = liaison.get("graine", graine_de("marche", mid) % (2**31))
    info = construire_col(liaison, port_a, port_b, score, rep / "usd", graine)
    noeud = {
        "id": mid,
        "type": "marche",
        "nom": liaison.get("nom", mid.replace("-", " → ")),
        "archetype": "element-naturel",
        "archetypeVoulu": archetype,
        "remarque": remarque,
        "ecart": score,
        "ecartDetail": parts,
        "generateur": f"col/{VERSION_MARCHE}",
        **info,
    }
    _exporter(rep, noeud)
    ecrire(rep / "noeud.json", json_stable(noeud))
    ecrire(rep / "cle", cle)
    return noeud, rep, True


def construire_terra(region: str, port: dict, cache: Path, journal=print):
    seuil = port["descripteur"]["id"]
    tid = f"terra-{region}-{seuil}"
    cle = _cle(VERSION, VERSION_MARCHE, region, port)
    rep = cache / "marches" / tid
    if (rep / "cle").exists() and (rep / "cle").read_text() == cle:
        return json.loads((rep / "noeud.json").read_text(encoding="utf-8")), rep, False
    journal(f"  terra incognita {tid} : construction")
    if rep.exists():
        shutil.rmtree(rep)
    (rep / "usd").mkdir(parents=True)
    info = construire_terra_usd(region, port, rep / "usd", graine_de("terra", tid) % (2**31))
    noeud = {"id": tid, "type": "terra", "nom": "Terra incognita", "invitation": {"region": region, "seuil": seuil, "genre": port["genre"]}, **info}
    _exporter(rep, noeud)
    ecrire(rep / "noeud.json", json_stable(noeud))
    ecrire(rep / "cle", cle)
    return noeud, rep, True
