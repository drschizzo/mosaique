"""Générateur de la forêt tempérée (région A). Exécuté au build, jamais dans le navigateur."""
import numpy as np

from mosaique_moteur import Terrain, fbm2
from mosaique_moteur import vegetation as veg
from mosaique_moteur.couleurs import hex_vers_srgb as c, melanger
from mosaique_moteur import formes
from mosaique_moteur.formes import ruban
from mosaique_moteur.maillage import Maillage
from mosaique_moteur.terrain import densifier, distance_polyligne, lisser01

SENTIER_PRINCIPAL = [(22, 44), (14, 22), (9, 4), (3, -9), (-12, -8), (-30, -2), (-48, 5), (-64, 2), (-74, 0), (-80, 0)]
SENTIER_NORD = [(3, -9), (5, -24), (1, -44), (-2, -60), (0, -72), (0, -80)]
RUISSEAU = [(46, -66), (40, -44), (44, -22), (36, 0), (40, 20), (32, 42), (28, 62)]


def generer(g):
    p = g.parametres
    taille = g.emprise
    t = Terrain.pour_emprise(taille, float(p.get("pasTerrain", 0.5)))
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
    lissage = int(round(9 / t.pas)) | 1
    m1, l1 = t.creuser_chemin(SENTIER_PRINCIPAL, largeur=2.6, transition=4.0, lissage=lissage)
    m2, l2 = t.creuser_chemin(SENTIER_NORD, largeur=2.2, transition=3.5, lissage=lissage)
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

    bord = lambda x, z: np.minimum.reduce([x + 80, 80 - x, z + 80, 80 - z])  # noqa: E731

    # --- arbres : quatre sapins, quatre feuillus ; les sapins dominent en altitude
    dens = float(p.get("densiteArbres", 0.6))
    d_bois = veg.densite_bruit(11, 40.0, -0.1, 1.6)
    pos_arbres = veg.disperser(t, rng, 3.1, lambda x, z: dens * d_bois(x, z) + 0.4 * lisser01(1 - bord(x, z) / 20), lambda x, z: proche(x, z, 3.5, 3.2))
    protos = [g.prototype(f"Arbres/Prototypes/Conifere{v}", veg.conifere(v), collision_rayon=0.06, collision_hauteur=0.5) for v in range(4)]
    protos += [g.prototype(f"Arbres/Prototypes/Feuillu{v}", veg.feuillu(v), collision_rayon=0.07, collision_hauteur=0.5) for v in range(4)]
    k = len(pos_arbres)
    altitude = lisser01((pos_arbres[:, 1] - 16) / 10)
    est_conifere = rng.uniform(0, 1, k) < 0.35 + 0.5 * altitude
    idx = np.where(est_conifere, rng.integers(0, 4, k), 4 + rng.integers(0, 4, k))
    ech = np.where(est_conifere, rng.uniform(8.5, 15.0, k), rng.uniform(6.5, 10.0, k))
    teintes = melanger(np.ones(3), c("#c8d6a0"), rng.uniform(0, 0.6, k)) * rng.uniform(0.85, 1.1, (k, 1))
    pos_arbres[:, 1] -= 0.15
    g.instancier("Arbres", protos, idx, pos_arbres, rng.uniform(0, 2 * np.pi, k), ech, teintes)

    # --- sous-bois : fougères et buissons (sans ombre portée pour les fougères)
    pf = veg.disperser(t, rng, 1.35, veg.densite_bruit(23, 14.0, 0.0, 1.5), lambda x, z: proche(x, z, 1.8, 1.6))
    fp = [g.prototype(f"Fougeres/Prototypes/Fougere{v}", veg.fougere(v)) for v in range(3)]
    kf = len(pf)
    g.instancier("Fougeres", fp, rng.integers(0, 3, kf), pf, rng.uniform(0, 2 * np.pi, kf), rng.uniform(0.8, 1.6, kf), melanger(np.ones(3), c("#d8e0a0"), rng.uniform(0, 0.5, kf)), portee=70, ombre=False)
    pb = veg.disperser(t, rng, 3.2, veg.densite_bruit(29, 18.0, 0.1, 1.4), lambda x, z: proche(x, z, 2.2, 1.8))
    bp = [g.prototype(f"Buissons/Prototypes/Buisson{v}", veg.buisson(v, ["#6d7f3a", "#5f7535", "#748a3e"][v])) for v in range(3)]
    kb = len(pb)
    g.instancier("Buissons", bp, rng.integers(0, 3, kb), pb, rng.uniform(0, 2 * np.pi, kb), rng.uniform(1.0, 2.4, kb), melanger(np.ones(3), c("#d8e0a0"), rng.uniform(0, 0.4, kb)), portee=120)

    # --- herbe et fleurs : très nombreuses, courte portée, sans ombre
    ouvert = veg.densite_bruit(37, 22.0, -0.2, 1.2)
    ph = veg.disperser(t, rng, 0.62, lambda x, z: ouvert(x, z) * (1 - 0.6 * lisser01((t.hauteur(x, z) - 24) / 6)), lambda x, z: proche(x, z, 1.3, 1.4))
    hp = [g.prototype(f"Herbe/Prototypes/Touffe{v}", veg.herbe(v, ["#6f9a45", "#7ca24e", "#5e8a3c", "#88a856"][v])) for v in range(4)]
    kh = len(ph)
    g.instancier("Herbe", hp, rng.integers(0, 4, kh), ph, rng.uniform(0, 2 * np.pi, kh), rng.uniform(0.7, 1.4, kh), melanger(np.ones(3), c("#e0e8b0"), rng.uniform(0, 0.5, kh)), portee=45, ombre=False)
    pl = veg.disperser(t, rng, 2.2, lambda x, z: 0.8 * lisser01(ouvert(x, z) - 0.6), lambda x, z: proche(x, z, 1.5, 1.5))
    lp = [g.prototype(f"Fleurs/Prototypes/Fleurs{v}", veg.fleurs(v, ["#e8d26a", "#f2f0ea", "#b48ad8", "#e27a5a"][v])) for v in range(4)]
    kl = len(pl)
    g.instancier("Fleurs", lp, rng.integers(0, 4, kl), pl, rng.uniform(0, 2 * np.pi, kl), rng.uniform(0.8, 1.3, kl), portee=40, ombre=False)

    # --- rochers instanciés, petits et moyens
    pr = veg.disperser(t, rng, 4.5, lambda x, z: 0.14 + 0.6 * lisser01((t.hauteur(x, z) - 22) / 8), lambda x, z: proche(x, z, 2.5, 1.0))
    rp = [g.prototype(f"Rochers/Prototypes/Rocher{v}", veg.rocher(v), collision_rayon=0.42, collision_hauteur=0.6) for v in range(4)]
    kr = len(pr)
    g.instancier("Rochers", rp, rng.integers(0, 4, kr), pr, rng.uniform(0, 2 * np.pi, kr), rng.uniform(0.6, 2.6, kr), portee=160)

    # --- géométrie propre (non instanciée) : blocs erratiques, éboulis, troncs couchés, galets du ruisseau
    ru = g.alea("uniques")
    blocs, obst_xz, obst_r = [], [], []
    pe = veg.disperser(t, ru, 6.5, lambda x, z: 0.35 + 0.5 * lisser01((t.hauteur(x, z) - 20) / 8), lambda x, z: proche(x, z, 4.0, 2.5))
    for x, y, z in pe:
        taille = ru.uniform(1.2, 4.2) if ru.uniform() < 0.25 else ru.uniform(0.5, 1.4)
        blocs.append(veg.rocher_unique(ru, taille, ru.choice(["#8a877f", "#7f7c74", "#958f84", "#77746c"]), subdivisions=3 if taille > 2.5 else 2).translater((x, y - 0.12 * taille, z)))
        if taille > 1.0:
            obst_xz.append((x, z))
            obst_r.append(0.42 * taille)
    g.maillage("Blocs", Maillage.fusionner(blocs), "roche")
    pt = veg.disperser(t, ru, 11.0, lambda x, z: 0.5 * d_bois(x, z), lambda x, z: proche(x, z, 4.5, 3.0))
    troncs = []
    for x, y, z in pt:
        L, r = ru.uniform(3.0, 7.0), ru.uniform(0.18, 0.32)
        troncs.append(veg.tronc_couche(ru, L, r).translater((x, y - 0.1, z)))
        obst_xz.append((x, z))
        obst_r.append(r + 0.5)
    g.maillage("Troncs", Maillage.fusionner(troncs), "ecorce")
    if eau_ligne is not None:
        galets = []
        for i in range(0, len(eau_ligne), 1):
            for _ in range(7):
                gx, gz = eau_ligne[i, 0] + ru.normal(0, 1.4), eau_ligne[i, 2] + ru.normal(0, 1.4)
                s = ru.uniform(0.15, 0.45)
                galets.append(veg.rocher_unique(ru, s, "#8d8a80", subdivisions=1, aplati=0.45).translater((gx, float(t.hauteur(gx, gz)) - 0.05, gz)))
        g.maillage("Galets", Maillage.fusionner(galets), "pierre")

    # --- ruines : murets de pierres sèches autour de la clairière et le long du sentier nord
    murets = []
    for (cx, cy, cz, r) in clairieres:
        arc = [(cx + (r + 4.5) * np.cos(a), cz + (r + 4.5) * np.sin(a)) for a in np.linspace(0.6, 4.6, 24)]
        murets.append(formes.muret(arc, ru, hauteur=0.9, couleur=c("#8e8a7e"), sol=t.hauteur))
    nord = densifier(SENTIER_NORD, 1.0)
    for cote in (-1, 1):
        dxz = np.gradient(nord, axis=0)
        n = np.stack([-dxz[:, 1], dxz[:, 0]], axis=1) / np.linalg.norm(dxz, axis=1, keepdims=True)
        bord_mur = (nord + n * 3.3 * cote)[10:52]
        murets.append(formes.muret(bord_mur, ru, hauteur=0.65, couleur=c("#8a8578"), sol=t.hauteur))
    g.maillage("Murets", Maillage.fusionner(murets), "pierre")
    g.obstacles("Obstacles", obst_xz, obst_r)
