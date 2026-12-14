"""Générateur du canyon du couchant (région B). Exécuté au build."""
import numpy as np

from mosaique_moteur import Terrain, fbm2, formes
from mosaique_moteur import vegetation as veg
from mosaique_moteur.couleurs import hex_vers_srgb as c, melanger
from mosaique_moteur.maillage import Maillage
from mosaique_moteur.terrain import densifier, distance_polyligne, lisser01

STRATES = ["#b0684a", "#c48660", "#d6a676", "#b9745a", "#dcbc90", "#a8644e", "#c99670", "#e2cba4"]


def terrasses(t, n=7, durete=0.75):
    """Profil en gradins : des corniches presque plates séparées de ressauts raides."""
    x = t * n
    k = np.floor(x)
    f = x - k
    f = np.clip((f - durete) / (1 - durete), 0, 1)
    return (k + f * f * (3 - 2 * f)) / n


def colonne(variante):
    """Cheminée de fée : fût tronconique surmonté d'un chapeau."""
    h = 1.0
    fut = formes.bosseler(formes.tronc(0.22, 0.13, h, 7, couleur=c("#c98458")), 0.03, 3.0, 300 + variante)
    chapeau = formes.bosseler(formes.icosphere(0.24, 1), 0.05, 2.5, 310 + variante).echelonner((1.1, 0.55, 1.0)).translater((0, h + 0.05, 0)).teinter(c("#8f4a32"))
    m = Maillage.fusionner([fut, chapeau])
    m.couleurs = m.couleurs * (0.8 + 0.3 * np.clip(m.points[:, 1:2], 0, 1))
    return [(m, "roche")]


def generer(g):
    p = g.parametres
    t = Terrain.pour_emprise(g.emprise, 1.0)
    X, Z = t.X, t.Z
    piste = densifier(p["piste"], 1.0)
    d, s = distance_polyligne(X, Z, piste)

    # --- largeur du fond variable, parois en gradins jusqu'au plateau
    largeur = 11.0 + 6.0 * (0.5 + 0.5 * fbm2(s * 0.0, s / 45.0, 3, 2, 1.0)) + 9.0 * lisser01((s - 150) / 40)
    fond = 4.0 - 0.012 * s + 0.25 * fbm2(X, Z, 8, 2, 12.0)
    plateau = 38.0 + 4.0 * fbm2(X, Z, 9, 3, 50.0)
    paroi = lisser01((d - largeur) / (16.0 + 6.0 * fbm2(X, Z, 12, 2, 30.0)))
    relief = terrasses(np.clip(paroi + 0.04 * fbm2(X, Z, 13, 3, 6.0), 0, 1))
    t.h = fond + (plateau - fond) * relief

    # --- piste damée
    masque_piste, ligne_piste = t.creuser_chemin(p["piste"], largeur=3.0, transition=3.0, lissage=11, profondeur=0.05)

    # --- balises de l'auteur : le sol se plie à leur assise
    for (bx, by, bz, r) in g.zones_aplanies():
        t.aplanir(bx, bz, r, by, transition=3.0)

    # --- contrat de bordure
    for seuil in g.seuils:
        t.raccorder_seuil(seuil, profondeur=14.0, marge=6.0)

    # --- couleurs : sable au fond, strates sur les parois, rouille sur le plateau
    pente = t.pente()
    hauteur_rel = (t.h - fond) / np.maximum(plateau - fond, 1)
    bande = (t.h + 1.8 * fbm2(X * 0.3, Z * 0.3, 21, 2, 4.0)) / 3.2
    pal = np.array([c(h) for h in STRATES])
    i0 = np.floor(bande).astype(int)
    f = lisser01((bande - i0 - 0.35) / 0.3)[..., None]  # strates franches mais sans crénelage
    strates = pal[i0 % len(pal)] * (1 - f) + pal[(i0 + 1) % len(pal)] * f
    strates = strates * (0.9 + 0.12 * fbm2(X, Z, 31, 2, 3.0))[..., None]
    sable = melanger(c("#d8b483"), c("#c9a06e"), 0.5 + fbm2(X, Z, 41, 3, 9.0))
    col = melanger(sable, strates, lisser01((pente - 0.35) / 0.3) + lisser01((hauteur_rel - 0.12) / 0.08))
    col = melanger(col, c("#9a5a3c"), lisser01((hauteur_rel - 0.93) / 0.05) * (1 - lisser01((pente - 0.5) / 0.3)))
    col = melanger(col, c("#e7cea2"), masque_piste * 0.85)
    g.terrain("Sol", t, col.reshape(-1, 3))
    g.courbe("Chemins/Piste", ligne_piste)

    rng = g.alea("decor")
    balises = g.zones_aplanies()

    def libre(x, z, marge_piste):
        dd, _ = distance_polyligne(x, z, densifier(p["piste"], 2.0))
        res = dd < marge_piste
        for (bx, _by, bz, _r) in balises:
            res |= np.hypot(x - bx, z - bz) < 3.5
        for seuil in g.seuils:
            sx, _, sz = seuil["pose"]["pos"]
            res |= np.hypot(x - sx, z - sz) < 12
        return res

    def fond_seulement(x, z):
        dd, _ = distance_polyligne(x, z, piste)
        return dd

    # cheminées de fée au pied des parois
    pc = veg.disperser(t, rng, 9.0, lambda x, z: 0.55 * lisser01(1 - np.abs(fond_seulement(x, z) - 13) / 6), lambda x, z: libre(x, z, 6.0))
    protos = [g.prototype(f"Colonnes/Prototypes/Colonne{v}", colonne(v), collision_rayon=0.2, collision_hauteur=1.0) for v in range(3)]
    k = len(pc)
    g.instancier("Colonnes", protos, rng.integers(0, 3, k), pc - [0, 0.3, 0], rng.uniform(0, 2 * np.pi, k), rng.uniform(6.0, 13.0, k))

    # blocs éboulés
    pb = veg.disperser(t, rng, 5.0, lambda x, z: 0.35 * lisser01(1 - np.abs(fond_seulement(x, z) - 11) / 8) + 0.05, lambda x, z: libre(x, z, 3.5))
    rp = [g.prototype(f"Blocs/Prototypes/Bloc{v}", veg.rocher(v, "#b06a46"), collision_rayon=0.42, collision_hauteur=0.6) for v in range(3)]
    k = len(pb)
    g.instancier("Blocs", rp, rng.integers(0, 3, k), pb, rng.uniform(0, 2 * np.pi, k), rng.uniform(0.7, 3.4, k), melanger(np.ones(3), c("#e0c0a0"), rng.uniform(0, 0.6, k)))

    # cactus et broussailles, au fond seulement
    pv = veg.disperser(t, rng, 3.2, lambda x, z: 0.28 * (fond_seulement(x, z) < 12), lambda x, z: libre(x, z, 2.5))
    vp = [
        g.prototype("Vegetation/Prototypes/Cactus0", veg.cactus(0), collision_rayon=0.1, collision_hauteur=1.0),
        g.prototype("Vegetation/Prototypes/Cactus1", veg.cactus(1), collision_rayon=0.1, collision_hauteur=1.0),
        g.prototype("Vegetation/Prototypes/Broussaille0", veg.buisson(2, "#8c8a55")),
        g.prototype("Vegetation/Prototypes/Broussaille1", veg.buisson(3, "#7d7a4a")),
    ]
    k = len(pv)
    est_cactus = rng.uniform(0, 1, k) < 0.3
    idx = np.where(est_cactus, rng.integers(0, 2, k), 2 + rng.integers(0, 2, k))
    ech = np.where(est_cactus, rng.uniform(1.6, 3.0, k), rng.uniform(0.8, 1.8, k))
    g.instancier("Vegetation", vp, idx, pv, rng.uniform(0, 2 * np.pi, k), ech, melanger(np.ones(3), c("#d8c890"), rng.uniform(0, 0.5, k)))
