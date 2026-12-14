"""Du stage USD composé d'un nœud (région, marche) aux fichiers livrés au navigateur."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics

from mosaique_moteur import formes
from mosaique_moteur.maillage import Maillage

from .glb import Glb

API_INSTANCE = "MosaiqueInstanceAPI"
API_INTERACTIF = "MosaiqueInteractifAPI"


def r3(v, d=3):
    return [round(float(x), d) + 0.0 for x in v]


def _couleur_constante(prim, defaut=(0.8, 0.8, 0.8)):
    pv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("displayColor")
    if pv and pv.HasAuthoredValue():
        v = pv.Get()
        if v is not None and len(v):
            return np.array(v[0], dtype=np.float64)
    return np.array(defaut)


def _materiau(prim, defaut="pierre"):
    a = prim.GetAttribute("mosaique:materiau")
    return str(a.Get()) if a and a.HasAuthoredValue() else defaut


def maillage_de(prim) -> Maillage | None:
    """Maillage local (repère du prim) d'un Mesh ou d'un gprim simple."""
    if prim.IsA(UsdGeom.Mesh):
        mesh = UsdGeom.Mesh(prim)
        pts = np.array(mesh.GetPointsAttr().Get(), dtype=np.float64)
        counts = np.array(mesh.GetFaceVertexCountsAttr().Get())
        idx = np.array(mesh.GetFaceVertexIndicesAttr().Get())
        if len(counts) and (counts == 3).all():
            faces = idx
        else:
            faces, k = [], 0
            for c in counts:  # triangulation en éventail
                for j in range(1, c - 1):
                    faces.append((idx[k], idx[k + j], idx[k + j + 1]))
                k += c
        pv = UsdGeom.PrimvarsAPI(mesh).GetPrimvar("displayColor")
        cols = np.array(pv.Get(), dtype=np.float64) if pv and pv.HasAuthoredValue() else None
        if cols is None or len(cols) != len(pts):
            cols = np.tile(cols[0] if cols is not None and len(cols) else np.array([0.8, 0.8, 0.8]), (len(pts), 1))
        return Maillage(pts, np.array(faces).reshape(-1, 3), cols)
    coul = _couleur_constante(prim)
    if prim.IsA(UsdGeom.Cube):
        s = float(UsdGeom.Cube(prim).GetSizeAttr().Get())
        return formes.boite(s, s, s, couleur=coul)
    if prim.IsA(UsdGeom.Cylinder):
        g = UsdGeom.Cylinder(prim)
        r, h = float(g.GetRadiusAttr().Get()), float(g.GetHeightAttr().Get())
        return formes.tronc(r, r, h, 10, y0=-h / 2, couleur=coul)
    if prim.IsA(UsdGeom.Cone):
        g = UsdGeom.Cone(prim)
        r, h = float(g.GetRadiusAttr().Get()), float(g.GetHeightAttr().Get())
        return formes.cone(r, h, 12, y0=-h / 2, couleur=coul)
    if prim.IsA(UsdGeom.Sphere):
        return formes.icosphere(float(UsdGeom.Sphere(prim).GetRadiusAttr().Get()), 1, couleur=coul)
    return None


def _appliquer(m: Maillage, M: Gf.Matrix4d) -> Maillage:
    A = np.array(M, dtype=np.float64)  # convention USD : p' = p · M
    r = m.copie()
    r.points = r.points @ A[:3, :3] + A[3, :3]
    if np.linalg.det(A[:3, :3]) < 0:
        r.faces = r.faces[:, [0, 2, 1]]
    return r


def cle_tuile(x, z, taille: float):
    return np.floor(np.asarray(x) / taille).astype(np.int64), np.floor(np.asarray(z) / taille).astype(np.int64)


def decouper(m: Maillage, taille: float):
    """Répartit les triangles d'un maillage en tuiles carrées (par centre de triangle). Ordre stable."""
    if not len(m.faces):
        return {}
    cent = m.points[m.faces].mean(axis=1)
    ki, kj = cle_tuile(cent[:, 0], cent[:, 2], taille)
    ordre = np.lexsort((kj, ki))
    ki, kj = ki[ordre], kj[ordre]
    coupures = np.flatnonzero((np.diff(ki) != 0) | (np.diff(kj) != 0)) + 1
    res = {}
    for groupe in np.split(ordre, coupures):
        f = m.faces[groupe]
        uniq, inv = np.unique(f, return_inverse=True)
        cle = (int(np.floor(cent[groupe[0], 0] / taille)), int(np.floor(cent[groupe[0], 2] / taille)))
        res[cle] = Maillage(m.points[uniq], inv.reshape(-1, 3), m.couleurs[uniq])
    return res


def _sphere_xz(points_xz, marge: float = 0.0):
    lo, hi = points_xz.min(axis=0), points_xz.max(axis=0)
    centre = (lo + hi) / 2
    return [round(float(centre[0]), 2), round(float(centre[1]), 2)], round(float(np.linalg.norm(hi - lo) / 2 + marge), 2)


def octets_maillage(nb_sommets: int, nb_triangles: int) -> int:
    """Mémoire GPU d'un maillage tel que livré : position f32×3, couleur u16×4, indices u16/u32."""
    return nb_sommets * (12 + 8) + nb_triangles * 3 * (4 if nb_sommets > 65535 else 2)


OCTETS_INSTANCE = 64 + 12  # matrice 4×4 f32 et couleur f32×3 côté three.js


def _trs(M: Gf.Matrix4d):
    t = Gf.Transform(M)
    q = t.GetRotation().GetQuat()
    im = q.GetImaginary()
    return r3(t.GetTranslation(), 4), [round(float(im[0]), 6), round(float(im[1]), 6), round(float(im[2]), 6), round(float(q.GetReal()), 6)], r3(t.GetScale(), 4)


def _est_rendu(prim) -> bool:
    img = UsdGeom.Imageable(prim)
    if not img:
        return True
    return img.ComputePurpose() in (UsdGeom.Tokens.default_, UsdGeom.Tokens.render) and img.ComputeVisibility() != UsdGeom.Tokens.invisible


class Exporteur:
    """Parcourt le sous-arbre `racine` d'un stage composé et en tire tout ce que le host doit savoir."""

    def __init__(self, stage: Usd.Stage, racine: str, tuile: float | None = 32.0):
        self.stage = stage
        self.tuile = tuile
        self.octets_gpu = 0
        self.triangles_uniques = 0
        self.nb_instances = 0
        self.nb_tuiles = 0
        self._meshes_protos: dict[tuple[str, int], tuple[int, float]] = {}
        self.racine = stage.GetPrimAtPath(racine)
        self.cache = UsdGeom.XformCache()
        self.M0inv = self.cache.GetLocalToWorldTransform(self.racine).GetInverse()
        self.ports, self.chemins, self.interactifs, self.instances = {}, {}, [], []
        self.obstacles: list[list[float]] = []
        self.sol = None
        self.triangles = 0
        # les prototypes d'instanciers ne sont dessinés qu'à travers leurs instances
        self.prototypes = {t for p in Usd.PrimRange(self.racine) if p.IsA(UsdGeom.PointInstancer) for t in UsdGeom.PointInstancer(p).GetPrototypesRel().GetTargets()}

    def monde(self, prim) -> Gf.Matrix4d:
        return self.cache.GetLocalToWorldTransform(prim) * self.M0inv

    # ------------------------------------------------------------------ parcours

    def detail(self) -> bytes:
        glb = Glb()
        enfants = self._noeud(glb, self.racine, Gf.Matrix4d(1), "statique", tuiler=self.tuile is not None)
        glb.racines.extend(enfants)
        return glb.octets()

    def _noeud(self, glb: Glb, prim, M_parent_inv: Gf.Matrix4d, nom: str, tuiler: bool = False) -> list[int]:
        """Exporte les géométries de `prim` (hors sous-instances) ; renvoie les nodes glTF créés."""
        par_mat: dict[str, list[Maillage]] = defaultdict(list)
        noeuds: list[int] = []
        it = iter(Usd.PrimRange(prim))
        for p in it:
            if p != prim and p.HasAPI(API_INSTANCE):
                noeuds.append(self._instance(glb, p))
                it.PruneChildren()
                continue
            if p.GetPath() in self.prototypes:
                it.PruneChildren()
                continue
            if p.IsA(UsdGeom.PointInstancer):
                noeuds.extend(self._instancier(glb, UsdGeom.PointInstancer(p), tuiler))
                it.PruneChildren()
                continue
            if p.GetTypeName() == "MosaiqueSeuil":
                self._port(p)
                continue
            if p.IsA(UsdGeom.BasisCurves):
                self._chemin(p)
                continue
            if p.HasAPI(API_INTERACTIF):
                self._interactif(p)
            self._collision(p)
            if p.IsA(UsdGeom.Mesh) and p.GetAttribute("mosaique:grille:hauteurs"):
                self._grille(p)
            if not _est_rendu(p):
                it.PruneChildren()
                continue
            m = maillage_de(p)
            if m is not None:
                par_mat[_materiau(p)].append(_appliquer(m, self.monde(p) * M_parent_inv))
        fusion = {mat: Maillage.fusionner(par_mat[mat]) for mat in sorted(par_mat)}
        for f in fusion.values():
            self.triangles += f.nb_triangles
            self.triangles_uniques += f.nb_triangles
        if not tuiler:
            prims = [(np.round(f.points, 3), f.faces, f.couleurs, mat) for mat, f in fusion.items()]
            for f in fusion.values():
                self.octets_gpu += octets_maillage(len(f.points), f.nb_triangles)
            mesh = glb.mesh(nom, prims)
            if mesh >= 0:
                noeuds.insert(0, glb.node(nom, mesh))
            return noeuds
        # géométrie statique découpée en tuiles : chargement étalé, culling fin
        par_tuile: dict[tuple[int, int], list] = defaultdict(list)
        for mat, f in fusion.items():
            for cle, morceau in decouper(f, self.tuile).items():
                par_tuile[cle].append((mat, morceau))
        statiques = []
        for (i, j) in sorted(par_tuile):
            morceaux = par_tuile[(i, j)]
            prims = [(np.round(m.points, 3), m.faces, m.couleurs, mat) for mat, m in morceaux]
            for _, m in morceaux:
                self.octets_gpu += octets_maillage(len(m.points), m.nb_triangles)
            tous = np.concatenate([m.points for _, m in morceaux])
            centre, rayon = _sphere_xz(tous[:, [0, 2]])
            mesh = glb.mesh(f"{nom}_{i}_{j}", prims)
            statiques.append(glb.node(f"{nom}_{i}_{j}", mesh, extras={"mosaique": {"tuile": {"cle": [i, j], "centre": centre, "rayon": rayon}}}))
            self.nb_tuiles += 1
        return statiques + noeuds

    def _instance(self, glb: Glb, p) -> int:
        ident = str(p.GetAttribute("mosaique:instance:id").Get() or p.GetName())
        Mw = self.monde(p)
        parent = p.GetParent()
        while parent != self.racine and not parent.HasAPI(API_INSTANCE):
            parent = parent.GetParent()
        Mp = self.monde(parent) if parent != self.racine else Gf.Matrix4d(1)
        t, r, s = _trs(Mw * Mp.GetInverse())
        self.instances.append({"id": ident, "position": r3(Mw.ExtractTranslation())})
        enfants = self._noeud(glb, p, Mw.GetInverse(), f"{ident}#geo")
        return glb.node(ident.replace("/", "_"), -1, t, r, s, enfants, extras={"mosaique": {"instance": ident}})

    def _instancier(self, glb: Glb, inst: UsdGeom.PointInstancer, tuiler: bool = False) -> list[int]:
        protos = inst.GetPrototypesRel().GetTargets()
        idx = np.array(inst.GetProtoIndicesAttr().Get())
        pos = np.array(inst.GetPositionsAttr().Get(), dtype=np.float64)
        ori = inst.GetOrientationsAttr().Get()
        rot = np.array([[q.GetImaginary()[0], q.GetImaginary()[1], q.GetImaginary()[2], q.GetReal()] for q in ori], dtype=np.float64)
        ech = np.array(inst.GetScalesAttr().Get(), dtype=np.float64)
        pv = UsdGeom.PrimvarsAPI(inst).GetPrimvar("mosaique:teinte")
        teinte = np.array(pv.Get(), dtype=np.float64) if pv and pv.HasAuthoredValue() else None
        a = inst.GetPrim().GetAttribute("mosaique:portee")
        portee = round(float(a.Get()), 1) if a and a.HasAuthoredValue() else None
        a = inst.GetPrim().GetAttribute("mosaique:ombre")
        ombre = bool(a.Get()) if a and a.HasAuthoredValue() else True
        Mi = self.monde(inst.GetPrim())
        if not Gf.IsClose(Mi, Gf.Matrix4d(1), 1e-9):
            raise ValueError(f"{inst.GetPath()} : un PointInstancer doit être à l'identité dans le moteur 0.1")
        noeuds = []
        for k, chemin in enumerate(protos):
            sel = idx == k
            if not sel.any():
                continue
            proto = self.stage.GetPrimAtPath(chemin)
            Mproto_inv = self.monde(proto).GetInverse()
            for p in Usd.PrimRange(proto):
                if p.IsA(UsdGeom.Cylinder) and p.HasAPI(UsdPhysics.CollisionAPI):
                    r = float(UsdGeom.Cylinder(p).GetRadiusAttr().Get())
                    for (x, _, z), s in zip(pos[sel], ech[sel]):
                        self.obstacles.append([round(x, 3), round(z, 3), round(r * s[0], 3)])
            parts = []
            for p in Usd.PrimRange(proto):
                if not _est_rendu(p):
                    continue
                m = maillage_de(p)
                if m is not None:
                    parts.append((_appliquer(m, self.monde(p) * Mproto_inv), _materiau(p)))
            n_inst = int(sel.sum())
            self.nb_instances += n_inst
            for j, (m, mat) in enumerate(parts):
                self.triangles += m.nb_triangles * n_inst
                cle_mesh = (str(chemin), j)
                if cle_mesh not in self._meshes_protos:
                    mesh = glb.mesh(f"{proto.GetName()}#{mat}", [(np.round(m.points, 4), m.faces, m.couleurs, mat)])
                    rayon_proto = float(np.linalg.norm(m.points[:, [0, 2]], axis=1).max()) if len(m.points) else 0.0
                    self._meshes_protos[cle_mesh] = (mesh, rayon_proto)
                    self.triangles_uniques += m.nb_triangles
                    self.octets_gpu += octets_maillage(len(m.points), m.nb_triangles)
                mesh, rayon_proto = self._meshes_protos[cle_mesh]
                base = f"{inst.GetPrim().GetName()}_{proto.GetName()}_{j}"
                extras = {"portee": portee, "ombre": ombre}
                if not tuiler:
                    self.octets_gpu += OCTETS_INSTANCE * n_inst
                    noeuds.append(glb.node(base, mesh, instances=(pos[sel], rot[sel], ech[sel], teinte[sel] if teinte is not None else None), extras={"mosaique": extras}))
                    continue
                psel, rsel, esel = pos[sel], rot[sel], ech[sel]
                tsel = teinte[sel] if teinte is not None else None
                ki, kj = cle_tuile(psel[:, 0], psel[:, 2], self.tuile)
                for (i, k) in sorted(set(zip(ki.tolist(), kj.tolist()))):
                    t = (ki == i) & (kj == k)
                    centre, rayon = _sphere_xz(psel[t][:, [0, 2]], rayon_proto * float(esel[t].max()))
                    self.octets_gpu += OCTETS_INSTANCE * int(t.sum())
                    noeuds.append(
                        glb.node(
                            f"{base}_{i}_{k}",
                            mesh,
                            instances=(psel[t], rsel[t], esel[t], tsel[t] if tsel is not None else None),
                            extras={"mosaique": extras | {"tuile": {"cle": [i, k], "centre": centre, "rayon": rayon}}},
                        )
                    )
        return noeuds

    # ------------------------------------------------------------- métadonnées

    def _port(self, p):
        M = self.monde(p)
        d = np.array(p.GetAttribute("mosaique:dir").Get(), dtype=np.float64)
        d = np.array(M.TransformDir(Gf.Vec3d(*d)))
        self.ports[str(p.GetAttribute("mosaique:id").Get())] = {
            "pos": r3(M.ExtractTranslation()),
            "dir": r3(d / np.linalg.norm(d), 5),
            "genre": str(p.GetAttribute("mosaique:genre").Get()),
            "largeur": float(p.GetAttribute("mosaique:largeur").Get()),
        }

    def _chemin(self, p):
        M = self.monde(p)
        pts = [r3(M.Transform(Gf.Vec3d(*v))) for v in UsdGeom.BasisCurves(p).GetPointsAttr().Get()]
        self.chemins[p.GetName()] = pts

    def _interactif(self, p):
        M = self.monde(p)
        self.interactifs.append(
            {
                "id": str(p.GetAttribute("mosaique:instance:id").Get() or p.GetName()),
                "position": r3(M.ExtractTranslation()),
                "action": str(p.GetAttribute("mosaique:interactif:action").Get()),
                "portee": float(p.GetAttribute("mosaique:interactif:portee").Get()),
                "libelle": str(p.GetAttribute("mosaique:interactif:libelle").Get()),
            }
        )

    def _collision(self, p):
        if p.IsA(UsdGeom.Cylinder) and p.HasAPI(UsdPhysics.CollisionAPI):
            M = self.monde(p)
            r = float(UsdGeom.Cylinder(p).GetRadiusAttr().Get())
            t = M.ExtractTranslation()
            s = Gf.Transform(M).GetScale()
            self.obstacles.append([round(t[0], 3), round(t[2], 3), round(r * max(s[0], s[2]), 3)])

    def _grille(self, p):
        o = p.GetAttribute("mosaique:grille:origine").Get()
        dims = p.GetAttribute("mosaique:grille:dims").Get()
        h = np.array(p.GetAttribute("mosaique:grille:hauteurs").Get(), dtype=np.float32)
        self.sol = {"origine": [float(o[0]), float(o[1])], "pas": float(p.GetAttribute("mosaique:grille:pas").Get()), "dims": [int(dims[0]), int(dims[1])], "hauteurs": h}

    def zone(self, defaut):
        a = self.racine.GetAttribute("mosaique:zone")
        if a and a.HasAuthoredValue():
            return [r3(v) for v in a.Get()]
        return defaut


# ----------------------------------------------------------------- lointain


def lointain(stage: Usd.Stage, racine: str, pas_terrain_m: float = 6.0, fraction_instances: float = 0.5) -> tuple[bytes, int]:
    """Version très allégée du nœud vue de l'extérieur : terrain sous-échantillonné, silhouettes."""
    ex = Exporteur(stage, racine)
    morceaux: dict[str, list[Maillage]] = defaultdict(list)
    for p in Usd.PrimRange(ex.racine):
        if p.IsA(UsdGeom.Mesh) and p.GetAttribute("mosaique:grille:hauteurs"):
            o = p.GetAttribute("mosaique:grille:origine").Get()
            nx, nz = p.GetAttribute("mosaique:grille:dims").Get()
            pas = float(p.GetAttribute("mosaique:grille:pas").Get())
            pas_terrain = max(1, int(round(pas_terrain_m / pas)))
            h = np.array(p.GetAttribute("mosaique:grille:hauteurs").Get(), dtype=np.float64).reshape(nz, nx)
            cols = np.array(UsdGeom.PrimvarsAPI(p).GetPrimvar("displayColor").Get(), dtype=np.float64)
            cols = cols.reshape(nz, nx, 3) if len(cols) == nx * nz else np.full((nz, nx, 3), 0.5)
            ix = np.unique(np.concatenate([np.arange(0, nx, pas_terrain), [nx - 1]]))
            iz = np.unique(np.concatenate([np.arange(0, nz, pas_terrain), [nz - 1]]))
            from mosaique_moteur import Terrain

            t = Terrain(0, 0, 1, len(ix), len(iz))
            t.X = (o[0] + ix * pas)[None, :].repeat(len(iz), 0)
            t.Z = (o[1] + iz * pas)[:, None].repeat(len(ix), 1)
            t.h = h[np.ix_(iz, ix)] - 0.3  # légèrement sous le détail
            masque = None
            # garder la forme réelle (marches : bande seulement) en reprenant le masque du détail
            idx_tri = np.array(UsdGeom.Mesh(p).GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
            if int((idx_tri < nx * nz).all(axis=1).sum()) < 2 * (nx - 1) * (nz - 1):
                masque = _masque_cellules(p, nx, nz, ix, iz)
            m = t.maillage(cols[np.ix_(iz, ix)].reshape(-1, 3), masque)
            morceaux["sol"].append(_appliquer(m, ex.monde(p)))
        elif p.IsA(UsdGeom.PointInstancer):
            inst = UsdGeom.PointInstancer(p)
            pos = np.array(inst.GetPositionsAttr().Get(), dtype=np.float64)
            ech = np.array(inst.GetScalesAttr().Get(), dtype=np.float64)[:, 0]
            idx = np.array(inst.GetProtoIndicesAttr().Get())
            protos = inst.GetPrototypesRel().GetTargets()
            garde = np.arange(len(pos)) % max(1, int(round(1 / fraction_instances))) == 0
            for k, chemin in enumerate(protos):
                proto = stage.GetPrimAtPath(chemin)
                feuillage = [q for q in Usd.PrimRange(proto) if q.IsA(UsdGeom.Mesh) and _materiau(q) in ("feuillage", "roche")]
                if not feuillage:
                    continue
                base = maillage_de(feuillage[0])
                lo, hi = base.boite_englobante()
                hauteur = float(hi[1])
                if hauteur * float(np.median(ech)) < 2.0:
                    continue  # trop petit pour être vu de loin
                rayon = float(max(hi[0] - lo[0], hi[2] - lo[2]) / 2)
                coul = base.couleurs.mean(axis=0)
                sil = formes.cone(rayon, hauteur, 4, couleur=coul) if _materiau(feuillage[0]) == "feuillage" else formes.icosphere(rayon, 0, couleur=coul).translater((0, hauteur / 2, 0))
                sel = (idx == k) & garde
                for (x, y, z), s in zip(pos[sel], ech[sel]):
                    morceaux["feuillage"].append(sil.echelonner(s * np.array([1.3, 1.0, 1.3])).translater((x, y, z)))
    glb = Glb()
    prims, tri = [], 0
    for mat in sorted(morceaux):
        f = Maillage.fusionner(morceaux[mat])
        tri += f.nb_triangles
        prims.append((np.round(f.points, 2), f.faces, f.couleurs, mat))
    mesh = glb.mesh("lointain", prims)
    glb.node("lointain", mesh, racine=True)
    return glb.octets(), tri


def _masque_cellules(p, nx, nz, ix, iz):
    """Cellules grossières dont tous les coins appartiennent à une cellule rendue du détail."""
    idx = np.array(UsdGeom.Mesh(p).GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    idx = idx[(idx < nx * nz).all(axis=1)]  # sans les jupes
    present = np.zeros(nx * nz, dtype=bool)
    present[idx.ravel()] = True
    present = present.reshape(nz, nx)
    sub = present[np.ix_(iz, ix)]
    return sub[:-1, :-1] & sub[1:, :-1] & sub[:-1, 1:] & sub[1:, 1:]
