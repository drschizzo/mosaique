"""Écriture USD déterministe : valeurs arrondies, ordre d'écriture stable."""
from __future__ import annotations

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, Vt

from .couleurs import MATERIAUX
from .maillage import Maillage
from .terrain import Terrain


def arrondir(a, decimales=3):
    return np.round(np.asarray(a, dtype=np.float64), decimales) + 0.0


def _pts(a):
    return Vt.Vec3fArray.FromNumpy(arrondir(a, 3).astype(np.float32))


def _cols(a):
    return Vt.Vec3fArray.FromNumpy(arrondir(np.clip(a, 0, 1), 4).astype(np.float32))


def _materiau(prim, nom: str):
    if nom not in MATERIAUX:
        raise ValueError(f"matériau inconnu du moteur : {nom} (connus : {', '.join(MATERIAUX)})")
    prim.CreateAttribute("mosaique:materiau", Sdf.ValueTypeNames.Token, custom=True).Set(nom)


def ecrire_maillage(stage: Usd.Stage, chemin: str, m: Maillage, materiau: str, collision: bool = False) -> UsdGeom.Mesh:
    mesh = UsdGeom.Mesh.Define(stage, chemin)
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreatePointsAttr(_pts(m.points))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(m.faces), 3, dtype=np.int32)))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(m.faces.ravel().astype(np.int32)))
    pv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("displayColor", Sdf.ValueTypeNames.Color3fArray, UsdGeom.Tokens.vertex)
    pv.Set(_cols(m.couleurs))
    lo, hi = m.boite_englobante() if len(m.points) else (np.zeros(3), np.zeros(3))
    mesh.CreateExtentAttr(_pts([lo, hi]))
    _materiau(mesh.GetPrim(), materiau)
    if collision:
        UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
    return mesh


def ecrire_terrain(stage: Usd.Stage, chemin: str, t: Terrain, couleurs, materiau: str = "sol", masque_cellules=None, jupe: float = 10.0, bords=None):
    """Terrain : maillage rendu + grille de hauteurs complète pour les collisions (UsdPhysics)."""
    mesh = ecrire_maillage(stage, chemin, t.maillage(couleurs, masque_cellules, jupe, bords), materiau, collision=True)
    p = mesh.GetPrim()
    p.CreateAttribute("mosaique:grille:origine", Sdf.ValueTypeNames.Float2, custom=True).Set(Gf.Vec2f(t.x0, t.z0))
    p.CreateAttribute("mosaique:grille:pas", Sdf.ValueTypeNames.Float, custom=True).Set(t.pas)
    p.CreateAttribute("mosaique:grille:dims", Sdf.ValueTypeNames.Int2, custom=True).Set(Gf.Vec2i(t.nx, t.nz))
    p.CreateAttribute("mosaique:grille:hauteurs", Sdf.ValueTypeNames.FloatArray, custom=True).Set(
        Vt.FloatArray.FromNumpy(arrondir(t.h.ravel(), 3).astype(np.float32))
    )
    return mesh


def ecrire_prototype(stage: Usd.Stage, chemin: str, parties, collision_rayon: float | None = None, collision_hauteur: float = 2.0):
    """Prototype d'instancier : liste de (Maillage, matériau) ; collision cylindrique facultative."""
    UsdGeom.Xform.Define(stage, chemin)
    for i, (m, mat) in enumerate(parties):
        ecrire_maillage(stage, f"{chemin}/{mat}_{i}", m, mat)
    if collision_rayon:
        cyl = UsdGeom.Cylinder.Define(stage, f"{chemin}/Collision")
        cyl.CreateRadiusAttr(float(round(collision_rayon, 3)))
        cyl.CreateHeightAttr(float(collision_hauteur))
        cyl.CreateAxisAttr("Y")
        cyl.CreatePurposeAttr(UsdGeom.Tokens.guide)
        UsdGeom.Xformable(cyl).AddTranslateOp().Set(Gf.Vec3d(0, collision_hauteur / 2, 0))
        UsdPhysics.CollisionAPI.Apply(cyl.GetPrim())


def ecrire_instancier(stage: Usd.Stage, chemin: str, prototypes: list[str], indices, positions, angles_y, echelles, teintes=None, portee: float | None = None, ombre: bool = True):
    """PointInstancer : rotation autour de Y uniquement, échelle uniforme, teinte par instance.

    `portee` : distance au-delà de laquelle le host ne dessine plus ces instances (herbe, petits objets).
    `ombre` : les instances projettent-elles une ombre ?
    """
    inst = UsdGeom.PointInstancer.Define(stage, chemin)
    if portee is not None:
        inst.GetPrim().CreateAttribute("mosaique:portee", Sdf.ValueTypeNames.Float, custom=True).Set(float(portee))
    if not ombre:
        inst.GetPrim().CreateAttribute("mosaique:ombre", Sdf.ValueTypeNames.Bool, custom=True).Set(False)
    rel = inst.CreatePrototypesRel()
    for p in prototypes:
        rel.AddTarget(Sdf.Path(p))
    inst.CreateProtoIndicesAttr(Vt.IntArray.FromNumpy(np.asarray(indices, dtype=np.int32)))
    inst.CreatePositionsAttr(_pts(positions))
    a = np.asarray(angles_y, dtype=np.float64) / 2
    q = arrondir(np.stack([np.cos(a), np.zeros_like(a), np.sin(a), np.zeros_like(a)], axis=1), 5)
    inst.CreateOrientationsAttr(Vt.QuathArray([Gf.Quath(float(w), float(x), float(y), float(z)) for w, x, y, z in q]))
    e = arrondir(echelles, 3)
    inst.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.stack([e, e, e], axis=1).astype(np.float32)))
    if teintes is not None:
        pv = UsdGeom.PrimvarsAPI(inst).CreatePrimvar("mosaique:teinte", Sdf.ValueTypeNames.Color3fArray, UsdGeom.Tokens.vertex)
        pv.Set(_cols(teintes))
    return inst


def ecrire_obstacles(stage: Usd.Stage, chemin: str, positions_xz, rayons, hauteur: float = 2.0):
    """Cylindres de collision (guides, non rendus) pour de la géométrie non instanciée : rochers, troncs."""
    UsdGeom.Scope.Define(stage, chemin)
    for i, ((x, z), r) in enumerate(zip(np.asarray(positions_xz, dtype=np.float64), np.asarray(rayons, dtype=np.float64))):
        cyl = UsdGeom.Cylinder.Define(stage, f"{chemin}/O{i:04d}")
        cyl.CreateRadiusAttr(float(round(r, 3)))
        cyl.CreateHeightAttr(float(hauteur))
        cyl.CreateAxisAttr("Y")
        cyl.CreatePurposeAttr(UsdGeom.Tokens.guide)
        UsdGeom.Xformable(cyl).AddTranslateOp().Set(Gf.Vec3d(round(float(x), 3), 0.0, round(float(z), 3)))
        UsdPhysics.CollisionAPI.Apply(cyl.GetPrim())


def ecrire_chemin(stage: Usd.Stage, chemin: str, points3d, role: str = "chemin"):
    """Courbe que le visiteur peut suivre (sentiers, axes de marche) : sert au pilote automatique et aux contrôles."""
    c = UsdGeom.BasisCurves.Define(stage, chemin)
    c.CreateTypeAttr(UsdGeom.Tokens.linear)
    c.CreateCurveVertexCountsAttr(Vt.IntArray([len(points3d)]))
    c.CreatePointsAttr(_pts(points3d))
    c.CreatePurposeAttr(UsdGeom.Tokens.guide)
    c.GetPrim().CreateAttribute("mosaique:role", Sdf.ValueTypeNames.Token, custom=True).Set(role)
    return c


def ecrire_zone(prim: Usd.Prim, polygone_xz):
    """Polygone praticable du nœud (repère local). Hors de toute zone, le visiteur ne passe pas."""
    prim.CreateAttribute("mosaique:zone", Sdf.ValueTypeNames.Float2Array, custom=True).Set(
        Vt.Vec2fArray.FromNumpy(arrondir(polygone_xz, 3).astype(np.float32))
    )


def nouveau_layer(chemin_fichier: str, racine: str) -> Usd.Stage:
    stage = Usd.Stage.CreateNew(chemin_fichier)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    p = UsdGeom.Xform.Define(stage, racine).GetPrim()
    stage.SetDefaultPrim(p)
    return stage
