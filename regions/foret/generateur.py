"""Générateur de la forêt tempérée (région A). Exécuté au build, jamais dans le navigateur."""
import numpy as np

from mosaique_moteur import Terrain, fbm2
from mosaique_moteur import vegetation as veg
from mosaique_moteur.couleurs import hex_vers_srgb as c, melanger
from mosaique_moteur.formes import ruban
from mosaique_moteur.terrain import densifier, distance_polyligne, lisser01

SENTIER_PRINCIPAL = [(22, 44), (14, 22), (9, 4), (3, -9), (-12, -8), (-30, -2), (-48, 5), (-64, 2), (-74, 0), (-80, 0)]
SENTIER_NORD = [(3, -9), (5, -24), (1, -44), (-2, -60), (0, -72), (0, -80)]
RUISSEAU = [(46, -66), (40, -44), (44, -22), (36, 0), (40, 20), (32, 42), (28, 62)]


def generer(g):
    p = g.parametres
    taille = g.emprise
    t = Terrain.pour_emprise(taille, 1.0)
    X, Z = t.X, t.Z

    # --- relief de base : collines douces, bordure qui se relève en crête boisée
    base = 15.0 + 5.0 * fbm2(X, Z, g.graine % 100000, octaves=4, echelle=55.0)
    bord = np.minimum.reduce([X + 80, 80 - X, Z + 80, 80 - Z])
    crete = 16.0 * lisser01(1 - bord / 18.0) + 3.0 * fbm2(X, Z, 77, 3, 9.0) * lisser01(1 - bord / 22.0)
    # la crête s'ouvre en col au droit de chaque seuil
    for s in g.seuils:
        sx, sy, sz = s["pose"]["pos"]
        ouverture = 1 - lisser01((np.hypot(X - sx, Z - sz) - 10.0) / 22.0)
        crete = crete * (1 - ouverture)
        base = base * (1 - ouverture) + sy * ouverture
    t.h = base + crete
    for s in g.seuils:
        t.raccorder_seuil(s, profondeur=26.0, marge=8.0)

    # --- sentiers (avant les raccords : ce sont les seuils qui ont le dernier mot)
    m1, l1 = t.creuser_chemin(SENTIER_PRINCIPAL, largeur=2.6, transition=4.0)
    m2, l2 = t.creuser_chemin(SENTIER_NORD, largeur=2.2, transition=3.5)
    chemin = np.maximum(m1, m2)

    # --- clairières déclarées par l'auteur dans scene.usda (portique)
    clairieres = g.zones_aplanies()
    for (cx, cy, cz, r) in clairieres:
        t.aplanir(cx, cz, r, cy, transition=6.0)

    # --- ruisseau
    lit = np.zeros_like(t.h)
    eau_ligne = None
    if p.get("ruisseau", True):
        ligne = densifier(RUISSEAU, 1.0)
        d, _ = distance_polyligne(X, Z, ligne)
        lit = 1 - lisser01((d - 1.2) / 3.0)
        hy = t.hauteur(ligne[:, 0], ligne[:, 1])
        k = np.ones(15) / 15
        hy = np.convolve(np.pad(hy, 7, mode="edge"), k, mode="valid")
        _, s = distance_polyligne(X, Z, ligne)
        cumul = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(ligne, axis=0), axis=1))])
        fond = np.interp(s, cumul, hy) - 1.3
        t.h = t.h * (1 - lit) + fond * lit
        eau_ligne = np.stack([ligne[:, 0], hy - 0.75, ligne[:, 1]], axis=1)

    # --- contrat de bordure : profils des seuils imposés exactement au bord
    for s in g.seuils:
        t.raccorder_seuil(s, profondeur=12.0, marge=6.0)

    # --- couleurs du sol
    pente = t.pente()
    n = fbm2(X, Z, 5, 3, 7.0)
    herbe = melanger(c("#5b8a3a"), c("#7a9a45"), 0.5 + 0.8 * n)
    herbe = melanger(herbe, c("#4a6e33"), lisser01((t.h - 22) / 10))
    sol = melanger(herbe, c("#8a7558"), lisser01((pente - 0.55) / 0.25))
    sol = melanger(sol, c("#7d8078"), lisser01((pente - 0.85) / 0.2))
    sol = melanger(sol, c("#9c7d55"), chemin * 0.95)
    sol = melanger(sol, c("#5a4f3c"), lit * 0.9)
    g.terrain("Sol", t, sol.reshape(-1, 3))

    # --- courbes suivables : pour le pilote automatique et les contrôles d'accessibilité
    g.courbe("Chemins/VersSentierOuest", l1)
    g.courbe("Chemins/VersSentierNord", l2)

    # --- eau
    if eau_ligne is not None:
        g.maillage("Ruisseau", ruban(eau_ligne, 2.6, 0.0, c("#3d6f86")), "eau")

    # --- végétation
    rng = g.alea("vegetation")
    lignes = [densifier(SENTIER_PRINCIPAL, 2.0), densifier(SENTIER_NORD, 2.0), densifier(RUISSEAU, 2.0)]

    def proche(x, z, marge_chemin, marge_eau):
        d1, _ = distance_polyligne(x, z, lignes[0])
        d2, _ = distance_polyligne(x, z, lignes[1])
        d3, _ = distance_polyligne(x, z, lignes[2])
        res = (d1 < marge_chemin) | (d2 < marge_chemin) | (d3 < marge_eau)
        for (cx, cy, cz, r) in clairieres:
            res |= np.hypot(x - cx, z - cz) < r + 2.5
        for s in g.seuils:
            sx, _, sz = s["pose"]["pos"]
            res |= np.hypot(x - sx, z - sz) < 14
        dep = g.manifeste["depart"]["pos"]
        res |= np.hypot(x - dep[0], z - dep[2]) < 6
        return res

    dens = float(p.get("densiteArbres", 0.6))
    d_bois = veg.densite_bruit(11, 40.0, -0.1, 1.6)
    pos_arbres = veg.disperser(t, rng, 4.2, lambda x, z: dens * d_bois(x, z) + 0.35 * lisser01(1 - np.minimum.reduce([x + 80, 80 - x, z + 80, 80 - z]) / 20), lambda x, z: proche(x, z, 3.5, 3.2))
    protos = []
    for v in range(3):
        protos.append(g.prototype(f"Arbres/Prototypes/Conifere{v}", veg.conifere(v), collision_rayon=0.06, collision_hauteur=0.5))
    for v in range(2):
        protos.append(g.prototype(f"Arbres/Prototypes/Feuillu{v}", veg.feuillu(v), collision_rayon=0.07, collision_hauteur=0.5))
    k = len(pos_arbres)
    altitude = lisser01((pos_arbres[:, 1] - 16) / 10)
    est_conifere = rng.uniform(0, 1, k) < 0.35 + 0.5 * altitude
    idx = np.where(est_conifere, rng.integers(0, 3, k), 3 + rng.integers(0, 2, k))
    ech = np.where(est_conifere, rng.uniform(8.5, 14.0, k), rng.uniform(6.5, 9.5, k))
    teintes = melanger(np.ones(3), c("#c8d6a0"), rng.uniform(0, 0.6, k)) * rng.uniform(0.85, 1.1, (k, 1))
    pos_arbres[:, 1] -= 0.15
    g.instancier("Arbres", protos, idx, pos_arbres, rng.uniform(0, 2 * np.pi, k), ech, teintes)

    # sous-bois
    pf = veg.disperser(t, rng, 1.9, veg.densite_bruit(23, 14.0, 0.0, 1.5), lambda x, z: proche(x, z, 1.8, 1.6))
    fp = [g.prototype("SousBois/Prototypes/Fougere", veg.fougere()), g.prototype("SousBois/Prototypes/Buisson0", veg.buisson(0)), g.prototype("SousBois/Prototypes/Buisson1", veg.buisson(1, "#5f7535"))]
    kf = len(pf)
    idx_f = np.where(rng.uniform(0, 1, kf) < 0.8, 0, 1 + rng.integers(0, 2, kf))
    ech_f = np.where(idx_f == 0, rng.uniform(0.8, 1.5, kf), rng.uniform(1.2, 2.4, kf))
    g.instancier("SousBois", fp, idx_f, pf, rng.uniform(0, 2 * np.pi, kf), ech_f, melanger(np.ones(3), c("#d8e0a0"), rng.uniform(0, 0.5, kf)))

    # rochers
    pr = veg.disperser(t, rng, 7.0, lambda x, z: 0.12 + 0.6 * lisser01((t.hauteur(x, z) - 22) / 8), lambda x, z: proche(x, z, 2.5, 1.0))
    rp = [g.prototype(f"Rochers/Prototypes/Rocher{v}", veg.rocher(v), collision_rayon=0.42, collision_hauteur=0.6) for v in range(3)]
    kr = len(pr)
    g.instancier("Rochers", rp, rng.integers(0, 3, kr), pr, rng.uniform(0, 2 * np.pi, kr), rng.uniform(0.8, 3.0, kr))
