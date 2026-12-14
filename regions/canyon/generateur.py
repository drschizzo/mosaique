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
    """Cheminée de fée : fût en tambours érodés, bandes de couleur, chapeau de roche dure. ~1 500 triangles."""
    rng = np.random.default_rng(300 + variante)
    tambours, y = [], 0.0
    n = 4 + variante % 3
    for k in range(n):
        h = rng.uniform(0.16, 0.28)
        r0 = 0.22 * (1 - 0.5 * k / n) * rng.uniform(0.9, 1.1)
        r1 = r0 * rng.uniform(0.78, 0.95)
        t = formes.cylindre((0, y, 0), (0, y + h, 0), r0, r1, 12, couleur=c(STRATES[(variante + k) % len(STRATES)]), bouchon=False)
        tambours.append(formes.bosseler(t, 0.025, 6.0, 300 + variante * 10 + k, octaves=2))
        col = formes.bosseler(formes.icosphere(r1 * 1.05, 1), 0.02, 5.0, 350 + k).echelonner((1, 0.35, 1)).translater((0, y + h, 0))
        tambours.append(col.teinter(c(STRATES[(variante + k + 3) % len(STRATES)]) * 0.9))
        y += h * 0.97
    chapeau = formes.bosseler(formes.icosphere(0.27, 2), 0.06, 3.0, 310 + variante, octaves=2).echelonner((1.15, 0.5, 1.05)).translater((0, y + 0.06, 0)).teinter(c("#8f4a32"))
    m = Maillage.fusionner(tambours + [chapeau])
    m.couleurs = m.couleurs * (0.78 + 0.3 * np.clip(m.points[:, 1:2] / max(y, 1e-6), 0, 1))
    return [(m, "roche")]


def arche(centre, tangente, portee, hauteur, epaisseur, rng) -> Maillage:
    """Arche naturelle : anneau balayé le long d'un demi-arc vertical, perpendiculaire à la piste, bosselé."""
    t = np.array([tangente[0], 0, tangente[1]], dtype=np.float64)
    t /= np.linalg.norm(t)
    lat = np.array([-t[2], 0, t[0]])
    segs, cotes = 90, 20
    a = np.linspace(-0.08, np.pi + 0.08, segs)
    axe = centre + np.outer(np.cos(a), lat) * portee / 2 + np.outer(np.sin(a), [0, 1, 0]) * hauteur
    # section : ellipse plus épaisse aux pieds
    epais = epaisseur * (1 + 0.9 * (1 - np.sin(np.clip(a, 0, np.pi))) ** 2)
    pts, cols = [], []
    for i in range(segs):
        d = axe[min(i + 1, segs - 1)] - axe[max(i - 1, 0)]
        d /= np.linalg.norm(d)
        u = np.cross(d, t)
        u /= np.linalg.norm(u)
        b = np.linspace(0, 2 * np.pi, cotes, endpoint=False)
        anneau = axe[i] + np.outer(np.cos(b), u) * epais[i] + np.outer(np.sin(b), t) * epais[i] * 0.75
        pts.append(anneau)
        cols.append(np.tile(c(STRATES[i // 9 % len(STRATES)]), (cotes, 1)))
    pts = np.concatenate(pts)
    faces = []
    for i in range(segs - 1):
        for j in range(cotes):
            k = (j + 1) % cotes
            p0, p1, q0, q1 = i * cotes + j, i * cotes + k, (i + 1) * cotes + j, (i + 1) * cotes + k
            faces += [[p0, q0, p1], [p1, q0, q1]]
    m = Maillage(pts, faces, np.concatenate(cols))
    # subdiviser n'est pas nécessaire : le bosselage multi-octave donne le grain
    return formes.bosseler(m, epaisseur * 0.35, 0.35, int(rng.integers(0, 2**31 - 1)), octaves=3)


def generer(g):
    p = g.parametres
    t = Terrain.pour_emprise(g.emprise, float(p.get("pasTerrain", 0.5)))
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
    masque_piste, ligne_piste = t.creuser_chemin(p["piste"], largeur=3.0, transition=3.0, lissage=int(round(11 / t.pas)) | 1, profondeur=0.05)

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
    pc = veg.disperser(t, rng, 3.8, lambda x, z: 0.5 * lisser01(1 - np.abs(fond_seulement(x, z) - 18) / 6), lambda x, z: libre(x, z, 6.0))
    protos = [g.prototype(f"Colonnes/Prototypes/Colonne{v}", colonne(v), collision_rayon=0.2, collision_hauteur=1.0) for v in range(6)]
    k = len(pc)
    g.instancier("Colonnes", protos, rng.integers(0, 6, k), pc - [0, 0.3, 0], rng.uniform(0, 2 * np.pi, k), rng.uniform(4.5, 11.0, k))

    # blocs éboulés instanciés
    pb = veg.disperser(t, rng, 3.6, lambda x, z: 0.35 * lisser01(1 - np.abs(fond_seulement(x, z) - 11) / 8) + 0.05, lambda x, z: libre(x, z, 3.5))
    rp = [g.prototype(f"Blocs/Prototypes/Bloc{v}", veg.rocher(v, "#b06a46"), collision_rayon=0.42, collision_hauteur=0.6) for v in range(4)]
    k = len(pb)
    g.instancier("Blocs", rp, rng.integers(0, 4, k), pb, rng.uniform(0, 2 * np.pi, k), rng.uniform(0.7, 3.4, k), melanger(np.ones(3), c("#e0c0a0"), rng.uniform(0, 0.6, k)), portee=180)

    # cactus et broussailles, au fond seulement
    pv = veg.disperser(t, rng, 2.0, lambda x, z: 0.32 * (fond_seulement(x, z) < 13) + 0.2 * (t.hauteur(x, z) > 34), lambda x, z: libre(x, z, 2.5))
    vp = [g.prototype(f"Vegetation/Prototypes/Cactus{v}", veg.cactus(v), collision_rayon=0.1, collision_hauteur=1.0) for v in range(4)]
    vp += [g.prototype(f"Vegetation/Prototypes/Broussaille{v}", veg.buisson(2 + v, ["#8c8a55", "#7d7a4a", "#9a8f5a"][v])) for v in range(3)]
    k = len(pv)
    est_cactus = rng.uniform(0, 1, k) < 0.3
    idx = np.where(est_cactus, rng.integers(0, 4, k), 4 + rng.integers(0, 3, k))
    ech = np.where(est_cactus, rng.uniform(1.6, 3.2, k), rng.uniform(0.8, 1.8, k))
    g.instancier("Vegetation", vp, idx, pv, rng.uniform(0, 2 * np.pi, k), ech, melanger(np.ones(3), c("#d8c890"), rng.uniform(0, 0.5, k)), portee=150)

    # herbe sèche et cailloux : très nombreux, courte portée, sans ombre
    ph = veg.disperser(t, rng, 0.6, lambda x, z: (0.6 * (fond_seulement(x, z) < 14) + 0.45 * (t.hauteur(x, z) > 34)) * (0.5 + fbm2(x, z, 61, 2, 10.0)), lambda x, z: libre(x, z, 1.8))
    hp = [g.prototype(f"Herbe/Prototypes/Touffe{v}", veg.herbe(10 + v, ["#b8a86a", "#a89858", "#c4b47a"][v])) for v in range(3)]
    k = len(ph)
    g.instancier("Herbe", hp, rng.integers(0, 3, k), ph, rng.uniform(0, 2 * np.pi, k), rng.uniform(0.6, 1.2, k), portee=45, ombre=False)
    pk = veg.disperser(t, rng, 0.5, lambda x, z: 0.55 * (fond_seulement(x, z) < 16), lambda x, z: libre(x, z, 1.6))
    kp = [g.prototype(f"Cailloux/Prototypes/Caillou{v}", [(formes.bosseler(formes.icosphere(0.5, 1), 0.15, 2.0, 700 + v).echelonner((1, 0.5, 0.8)).teinter(c(STRATES[v * 2])), "roche")]) for v in range(4)]
    k = len(pk)
    g.instancier("Cailloux", kp, rng.integers(0, 4, k), pk, rng.uniform(0, 2 * np.pi, k), rng.uniform(0.08, 0.3, k), melanger(np.ones(3), c("#d0b090"), rng.uniform(0, 0.5, k)), portee=35, ombre=False)

    # --- géométrie propre : éboulis au pied des parois, gros blocs, arche, habitats troglodytes
    ru = g.alea("uniques")
    eboulis, obst_xz, obst_r = [], [], []
    pe = veg.disperser(t, ru, 1.15, lambda x, z: 0.75 * lisser01(1 - np.abs(fond_seulement(x, z) - 15) / 5), lambda x, z: libre(x, z, 4.0))
    for x, y, z in pe:
        taille = ru.uniform(0.25, 1.1) if ru.uniform() < 0.9 else ru.uniform(1.5, 4.5)
        sub = 1 if taille < 0.6 else (2 if taille < 2.5 else 3)
        eboulis.append(veg.rocher_unique(ru, taille, STRATES[int(ru.integers(0, len(STRATES)))], subdivisions=sub).translater((x, y - 0.1 * taille, z)))
        if taille > 1.2:
            obst_xz.append((x, z))
            obst_r.append(0.42 * taille)
    g.maillage("Eboulis", Maillage.fusionner(eboulis), "roche")

    ia = int(len(piste) * float(p.get("arche", 0.55)))
    centre = np.array([piste[ia, 0], float(t.hauteur(piste[ia, 0], piste[ia, 1])) - 1.0, piste[ia, 1]])
    tang = piste[min(ia + 3, len(piste) - 1)] - piste[max(ia - 3, 0)]
    n = np.array([-tang[1], tang[0]]) / np.linalg.norm(tang)
    # les pieds de l'arche s'appuient sur les parois, là où le sol est déjà 9 m au-dessus de la piste
    pieds = []
    for cote in (-1, 1):
        r = 4.0
        while r < 70 and t.hauteur(centre[0] + n[0] * cote * r, centre[2] + n[1] * cote * r) < centre[1] + 10:
            r += 0.5
        pieds.append(cote * r)
    milieu = (pieds[0] + pieds[1]) / 2
    centre = centre + np.array([n[0] * milieu, 0, n[1] * milieu])
    portee_arche = pieds[1] - pieds[0]
    g.maillage("Arche", arche(centre, tang, portee_arche, 24.0, 2.4, ru), "roche")
    for cote in (-1, 1):
        obst_xz.append((centre[0] + n[0] * cote * portee_arche / 2, centre[2] + n[1] * cote * portee_arche / 2))
        obst_r.append(5.0)

    maisons = []
    for amas in range(4):
        j = int(len(piste) * (0.2 + 0.2 * amas))
        px, pz = piste[j]
        tg = piste[min(j + 2, len(piste) - 1)] - piste[max(j - 2, 0)]
        nn = np.array([-tg[1], tg[0]]) / np.linalg.norm(tg) * (1 if amas % 2 else -1)
        for m in range(10):
            d = 24.0 + ru.uniform(0, 8)
            x, z = px + nn[0] * d + ru.normal(0, 4), pz + nn[1] * d + ru.normal(0, 4)
            y = float(t.hauteur(x, z))
            w, h, l = ru.uniform(2.0, 4.0), ru.uniform(1.8, 3.4), ru.uniform(2.0, 3.5)
            b = formes.boite(w, h, l, (0, h / 2 - 0.3, 0), couleur=c("#c99a70") * ru.uniform(0.85, 1.05))
            porte = formes.boite(0.7, 1.1, 0.1, (0, 0.55, -l / 2 - 0.02), couleur=c("#3a2418"))
            fen = formes.boite(0.5, 0.4, 0.1, (w * 0.25, h * 0.65, -l / 2 - 0.02), couleur=c("#3a2418"))
            poutres = [formes.cylindre((-w / 2 + 0.3 + q * (w - 0.6) / 3, h - 0.5, -l / 2 - 0.4), (-w / 2 + 0.3 + q * (w - 0.6) / 3, h - 0.5, l / 2 + 0.4), 0.06, 0.06, 5, couleur=c("#6a4a30")) for q in range(4)]
            maisons.append(Maillage.fusionner([b, porte, fen] + poutres).tourner_y(ru.uniform(0, 2 * np.pi)).translater((x, y, z)))
    g.maillage("Habitats", Maillage.fusionner(maisons), "pierre")
    g.obstacles("Obstacles", obst_xz, obst_r)
